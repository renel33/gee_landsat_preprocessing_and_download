"""
Classes for modules that download from GEE
"""

import os
import requests
from datetime import datetime, timedelta
import dateparser
import tempfile
import subprocess
import time
import concurrent.futures

import ee
import google

credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

from pyveg.src.date_utils import (
    find_mid_period,
    get_num_n_day_slices,
    slice_time_period_into_n,
    slice_time_period,
)
from pyveg.src.file_utils import download_and_unzip
from pyveg.src.coordinate_utils import get_region_string, get_region_string2
from pyveg.src.gee_interface import (prep_oli, prep_etm)
from pyveg.src.gee_interface import add_NDVI, add_NDWI, add_SAVI, rename_oli_l2

from pyveg.src.pyveg_pipeline import BaseModule, logger

# silence google API WARNING
import logging

logging.getLogger("googleapiclient.discovery_cache").setLevel(logging.ERROR)


class LandsatDownloaderModule(BaseModule):
    """
    Most of the code needed to download images from GEE is common to all
    types of data, so we put it in this base class, and have data-type-specific
    code in subclasses.
    """

    def __init__(self, name):
        super().__init__(name)
        # some parameters that are common to all Downloaders
        self.params += [
            ("collection_name", [str]),
            ("coords", [list, tuple]),
            ("region_size", [float]),
            ("date_range", [list, tuple]),
            ("priority_date", [list, tuple]),
            ("deciduous", [float]),
            ("composite_method", [str]),
            ("scale", [int]),
            ("output_location", [str]),
            ("output_location_type", [str]),
            ("replace_existing_files", [bool]),
        ]
        return

    def set_default_parameters(self):
        """
        Set some basic defaults that should be common to all downloaders.
        Note that these can be overriden by either values held by a parent Sequence
        or by calling configure() with a configuration dictionary.
        """
        super().set_default_parameters()
        if not "region_size" in vars(self):
            self.region_size = 0.08
        if not "scale" in vars(self):
            self.scale = 10
        if not "output_location" in vars(self):
            self.set_output_location()
        if not "output_location_type" in vars(self) or not self.output_location_type:
            self.output_location_type = "local"
        if not "replace_existing_files" in vars(self):
            self.replace_existing_files = False

        return

    def set_output_location(self, output_location=None):
        """
        If provided an output directory name, set it here,
        otherwise, construct one from coords and collection name.

        Parameters
        ==========
        output_location: tuple of strings (location, location_type)

        """
        if output_location:
            self.output_location = output_location
            

        elif ("coords" in vars(self)) and ("collection_name" in vars(self)):
            self.output_location = (
                "gee_" + self.collection_name.replace("/", "-")
            )

        else:
            raise RuntimeError(
                """
            {}: need to set collection_name and coords before calling set_output_location()
            """.format(
                    self.name
                )
            )

    def prep_data(self, date_range, priority_date, composite_method="median"):
        
        geom = ee.Geometry.Polygon(self.coords[0])
        point = ee.Geometry.Point(self.coords[1])
        
        deciduous = self.deciduous
        
        start_date, end_date = date_range
        
        dates = (priority_date, start_date, end_date)

        if deciduous > 10:
            start_date = priority_date
        
        etm_sr = ee.ImageCollection("LANDSAT/LE07/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
        etm_pan = ee.ImageCollection("LANDSAT/LE07/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
        oli_sr = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
        oli_pan = ee.ImageCollection("LANDSAT/LC08/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
        oli9_sr = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
        oli9_pan = ee.ImageCollection("LANDSAT/LC09/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
        
        dem = ee.ImageCollection("COPERNICUS/DEM/GLO30").select("DEM").filterBounds(geom).first()
        
        etm_col = etm_sr.combine(etm_pan)
        etm_col = etm_col.map(prep_etm)
        oli_col = oli_sr.combine(oli_pan)
        oli_col = oli_col.map(prep_oli)
        oli9_col = oli9_sr.combine(oli9_pan)
        oli9_col = oli9_col.map(prep_oli)
        
        if datetime.strptime(start_date, "%Y-%m-%d").year < 2013:
            col = etm_col.merge(oli_col).merge(oli9_col)
        else:
           col = oli_col.merge(oli9_col)

        dataset_size = 2
        
        # concrete class will do more filtering, and prepare Images for download
        logger.debug("Prepping images for download.")
        image_list = self.prep_images(col, dem, dates, dataset_size, composite_method)
        url_list = []
        logger.debug("Getting image download URLs.")

        if len(image_list) == 0:
            logger.info("No images found in this date range, skipping.")
            return []
        
        def get_url(image):
            try:
                url = image.getDownloadURL({
                                    'region': geom,
                                    'scale': 15,
                                    'filePerBand': False
                                })
                logger.debug(f"Got URL: {url}.")
                #print("URL: ", url)
                return url
            
            except Exception as e:
                print(e)
                logger.info("Unable to get URL: {}".format(e))
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            url_list = list(executor.map(get_url, image_list))

        # filter out None values if any
        url_list = [url for url in url_list if url is not None]

        return url_list


    def download_data(self, download_urls, download_location):
        """
        Download zip file(s) from GEE to configured output location.

        Parameters
        ---------
        download_urls: list of strings (URLs) from gee_prep_data
        download_location: str, this will generally be <base_dir>/<date>/RAW

        Returns:
        --------
        bool, True if downloaded something, False otherwise
        """

        if len(download_urls) == 0:
            logger.info("{}: No URLs found for {}".format(self.name, self.coords))
            return False

        # download files and unzip to temporary directory
        tempdir = tempfile.TemporaryDirectory()

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = {executor.submit(download_and_unzip, download_url, tempdir.name): download_url for download_url in download_urls}

            for future in concurrent.futures.as_completed(futures):
                try:
                    #print("Downloading from URL")
                    filenames, image_size = future.result()

                except RuntimeError as e:
                    return False

        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True

    def run(self):
        self.prepare_for_run()
                
        start_date, end_date = self.date_range
        priority_date = self.priority_date[0]
        
        date_range = (start_date, end_date)
        
        location = self.join_path(self.output_location, priority_date)
        
        logger.debug("{} Will check for existing files in {}".format(self.name, location))
        if not self.replace_existing_files and self.check_for_existing_files(
            location, self.num_files_per_point):
            return self.run_status
        
        #print(f"Downloading images for tile {os.path.basename(self.output_location)}")
        
        urls = self.prep_data(date_range, priority_date, composite_method=self.composite_method)
        logger.debug(
            "{}: got URL {} for date range {}".format(self.name, urls, date_range))
        
        download_locations = []
        for attempt in range(11):
            downloaded_ok = self.download_data(urls, location)
            if downloaded_ok:
                self.run_status["succeeded"] += 1
                logger.info("{}: download succeeded for date range {}".format(self.name, date_range))
                download_locations.append(location)
                with open(f"/{location.split('/')[1]}/{location.split('/')[2]}/{location.split('/')[3]}/downloaded.txt", "a") as f:
                    f.write(f"{location} SUCCEEDED on attempt: {attempt} \n")
                break
            
            elif attempt < 10:
                logger.error("Hit GEE's concurrency limit, sleeping before trying again.")
                time.sleep(1)
                continue
                
            else:
                self.run_status["failed"] += 1
                logger.error("{}: download did not succeed for date range {}".format(self.name, date_range))
                with open(f"/{location.split('/')[1]}/{location.split('/')[2]}/{location.split('/')[3]}/downloaded.txt", "a") as f:
                    f.write(f"{location} FAILED \n")
                os.rmdir(location)
                os.rmdir(self.join_path(self.output_location, priority_date))
                pass
                
        self.is_finished = True
        return self.run_status
    

class LandsatDownloader(LandsatDownloaderModule):
    """
    Specialization of the DownloaderModule class, to deal with
    imagery from Sentinel 2 or Landsat 5-8 satellites, and
    get NDVI band from combining red and near-infra-red.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
            ("mask_cloud", [bool]),
            ("cloudy_pix_flag", [str]),
            ("cloudy_pix_frac", [int]),
            ("bands", [list]),
            ("time_per_point", [str]),
            ("num_files_per_point", [int]),
        ]

    def set_default_parameters(self):
        """
        Set some defaults.  Note that these can be overriden, either
        by parent Sequence, or by calling configure() with a dict.
        """
        super().set_default_parameters()
        self.mask_cloud = True
        self.cloudy_pix_frac = 50
        self.num_files_per_point = 10
        self.scale = 15
        self.region_size = 0.10

    def prep_images(self, dataset, dem, dates, dataset_size, composite_method="median"):
        
        priority_date, start_date, end_date = ee.Date(dates[0]), ee.Date(dates[1]), ee.Date(dates[2])
        
        masks = dataset.select(["cloudMask"])
        
        if composite_method == "mosaic":            
            
            # sort imagecollection so most recent image is the first in the collection
            sorted_dataset = dataset.filterDate(start_date, end_date)
            sorted_dataset = sorted_dataset.sort('system:time_start', False)
            image = sorted_dataset.mosaic()

        elif composite_method == "median":
            
            # Filter the images by a date range around the priority date
            sorted_dataset = dataset.filterDate(start_date, end_date)
            
            image = sorted_dataset.median()
            
        elif composite_method == "mean":
            
            # Filter the images by a date range around the priority date
            sorted_dataset = dataset.filterDate(start_date, end_date)
            
            image = sorted_dataset.mean()
            
        elif composite_method == "outlier_mean":
            
            if dataset_size > 1:
                # Calculate the 1st and 99th percentiles of the image collection.
                lower_bound = dataset.reduce(ee.Reducer.percentile([5]))
                upper_bound = dataset.reduce(ee.Reducer.percentile([95]))
                
                # Apply the mask to each image in the collection.
                def mask_and_reduce(img):
                    # Create a mask that is True for pixels that are not outliers.
                    mask = img.gt(lower_bound).And(img.lt(upper_bound))

                    # Apply the mask to the image.
                    return img.updateMask(mask)

                filtered_collection = dataset.map(mask_and_reduce)

                image = filtered_collection.mean()
            
            else:
                image = dataset.first()
                
        if dataset.size().getInfo() == 0:
            logger.info("No images found in this date range, skipping.")
            log_msg = "WARN >>> No data found."
            return [], []
        
        else:
            
            image = add_NDVI(image, "Red", "NIR")
            
            image_list = [image.select("Blue").toUint16(), image.select("Green").toUint16(), image.select("Red").toUint16(), 
                        image.select("NIR").toUint16(), image.select("SWIR1").toUint16(), 
                        image.select("SWIR2").toUint16(), image.select("Pan").multiply(2**16).toUint16(), image.select("NDVI").multiply(2**16).toUint16()]
            
            dem_list = [dem.toUint16()]
            
            masks = masks.map(lambda image: image.Not())
            
            masks_list = [masks.sum().toUint16()]
            
            image_list = image_list + masks_list + dem_list
            
            return image_list