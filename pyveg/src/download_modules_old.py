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
        
        start_date = datetime.strftime(datetime.strptime(start_date, "%Y-%m-%d") - timedelta(days=8), "%Y-%m-%d")
        end_date = datetime.strftime(datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=8), "%Y-%m-%d")
        
        dates = (priority_date, start_date, end_date)

        if deciduous > 10:
            end_date = datetime.strftime(datetime.strptime(start_date, "%Y-%m-%d") + timedelta(days=16), "%Y-%m-%d")
            start_date = priority_date
        
        etm_sr = ee.ImageCollection("LANDSAT/LE07/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        etm_pan = ee.ImageCollection("LANDSAT/LE07/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        oli_sr = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        oli_pan = ee.ImageCollection("LANDSAT/LC08/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        
        #oli9_sr = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        #oli9_pan = ee.ImageCollection("LANDSAT/LC09/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        
        dem = ee.ImageCollection("COPERNICUS/DEM/GLO30").select("DEM").filterBounds(point).first()
        
        etm_col = etm_sr.combine(etm_pan)
        etm_col = etm_col.map(prep_etm)
        oli_col = oli_sr.combine(oli_pan)
        oli_col = oli_col.map(prep_oli)
        
        #oli9_col = oli9_sr.combine(oli9_pan)
        #oli9_col = oli9_col.map(prep_oli)
        
        #if datetime.strptime(start_date, "%Y-%m-%d").year < 2013:
        #    col = etm_col.merge(oli_col) #.merge(oli9_col)
        #else:
        #    col = oli_col #.merge(oli9_col)
        #    col = col.filterDate(start_date, ee.Date(end_date))
        
        col = etm_col 
           
        logger.debug("Getting ImageCollection sizes.")
        etm_sr_size = etm_sr.size().getInfo()
        oli_sr_size = oli_sr.size().getInfo()
        #oli9_sr_size = oli9_sr.size().getInfo()
        
        #print(f"ETM SR size: {etm_sr_size}, OLI SR size: {oli_sr_size}, OLI9 SR size: {oli9_sr_size}")
        dataset_size = etm_sr_size + oli_sr_size # + oli9_sr_size
            
        if dataset_size == 0:
            logger.info("No images found in this date range, skipping.")
            log_msg = "WARN >>> No data found."
            return []
        
        # concrete class will do more filtering, and prepare Images for download
        logger.debug("Prepping images for download.")
        image_list = self.prep_images(col, dem, dates, dataset_size, composite_method)
        url_list = []
        logger.debug("Getting image download URLs.")
        
        for image in image_list:
            # get a URL from which we can download the resulting data
            try:
                url = image.getDownloadURL({
                                    'region': geom,
                                    'scale': 15,
                                    'filePerBand': True
                                })
                logger.debug(f"Got URL: {url}.")
                url_list.append(url)
                print("URL: ", url)
                #logger.info("Retrieved URL")
               
            except Exception as e:
                print(e)
                logger.info("Unable to get URL: {}".format(e))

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
        '''if len(download_urls) == 0:
            logger.info("{}: No URLs found for {}".format(self.name, self.coords))
            return False
        # download files and unzip to temporary directory
        tempdir = tempfile.TemporaryDirectory()
        for download_url in download_urls:
            try:
                _, image_size = download_and_unzip(download_url, tempdir.name)
                print("downloaded")
            except RuntimeError as e:
                
                return False
            
        if image_size <= 100:
            return False
        logger.debug("{}: Wrote zipfiles to {}".format(self.name, tempdir.name))
        logger.info("{}: Will download to {}".format(self.name, download_location))
        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True'''

        if len(download_urls) == 0:
            logger.info("{}: No URLs found for {}".format(self.name, self.coords))
            return False

        # download files and unzip to temporary directory
        tempdir = tempfile.TemporaryDirectory()

        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = {executor.submit(download_and_unzip, download_url, tempdir.name): download_url for download_url in download_urls}

            for future in concurrent.futures.as_completed(futures):
                try:
                    print("Downloading from URL")
                    _, image_size = future.result()

                except RuntimeError as e:
                    return False

        #logger.debug("{}: Wrote zipfiles to {}".format(self.name, tempdir.name))
        #logger.info("{}: Will download to {}".format(self.name, download_location))
        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True

    def run(self):
        self.prepare_for_run()
                
        start_date, end_date = self.date_range
        priority_date = self.priority_date[0]
        
        date_range = (start_date, end_date)
        
        location = self.join_path(self.output_location, start_date)
        
        logger.debug("{} Will check for existing files in {}".format(self.name, location))
        if not self.replace_existing_files and self.check_for_existing_files(
            location, self.num_files_per_point):
            return self.run_status
        
        #print(f"Downloading images for tile {os.path.basename(self.output_location)}")
        
        urls = self.prep_data(date_range, priority_date, composite_method=self.composite_method)
        logger.debug(
            "{}: got URL {} for date range {}".format(self.name, urls, date_range))
        
        download_locations = []
        for attempt in range(10):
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
                os.rmdir(self.join_path(self.output_location, datetime.strftime(priority_date, "%Y-%m-%d")))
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
        self.num_files_per_point = 9
        self.scale = 15
        self.region_size = 0.10

    def prep_images(self, dataset, dem, dates, dataset_size, composite_method="median"):
        
        priority_date, start_date, end_date = ee.Date(dates[0]), ee.Date(dates[1]), ee.Date(dates[2])
        
        masks = dataset.select(["cloudMask"])
        
        if composite_method == "mosaic":
            
            # sort imagecollection so most recent image is the first in the collection
            
            sorted_dataset = dataset.filterDate(start_date, end_date)
            
            # Define a function that scales and masks Landsat 8 surface reflectance images.
            def prep_sr_l8(image):
                # Develop masks for unwanted pixels (fill, cloud, cloud shadow).
                qa_mask = image.select('QA_PIXEL').bitwiseAnd(int('11111', 2)).eq(0)
                saturation_mask = image.select('QA_RADSAT').eq(0)

                # Replace original bands with scaled bands and apply masks.
                return (
                    image.updateMask(qa_mask).updateMask(saturation_mask)
                )

            # This function masks clouds and adds quality bands to Landsat 8 images.
            def add_quality_bands(image):
                # Normalized difference vegetation index.
                ndvi = image.normalizedDifference(['NIR', 'Red'])
                
                return prep_sr_l8(image).addBands([ndvi])
            
            # Load a 2014 Landsat 8 ImageCollection.
            # Map the cloud masking and quality band function over the collection.
            dataset = dataset.filterDate(start_date, end_date).map(add_quality_bands)
        
            # Create a greenest pixel composite.
            image = dataset.qualityMosaic('nd')

        elif composite_method == "median":
            
            # Filter the images by a date range around the priority date
            sorted_dataset = dataset.filterDate(start_date, end_date)
            
            image = sorted_dataset.median()
            
        elif composite_method == "mean":
            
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
            
            image_list = [image.select("Blue"), image.select("Green"), image.select("Red"), 
                        image.select("NIR"), image.select("SWIR1"), 
                        image.select("SWIR2"), image.select("Pan"), image.select("NDVI")]
            
            dem_list = [dem]

            #images = dataset.toList(dataset.size())
            #masks = []
            #for i in range(images.size().getInfo()):
            #    image = ee.Image(images.get(i)).select(['cloudMask']).rename([f'cloudMask{i}'])
            #    masks.append(image)
            
            masks = masks.map(lambda image: image.Not())
            
            masks_list = [masks.sum()]
            
            image_list = image_list + masks_list + dem_list
            
            return image_list


'''class DownloaderModule(BaseModule):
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
            ("date_range", [list, tuple]),
            ("region_size", [float]),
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
            #self.output_location = output_location[0]
            self.output_location = os.path.join(output_location, (
                "gee_" + self.name
            ))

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

    def prep_data(self, date_range):
        """
        Interact with the Google Earth Engine API to get in ImageCollection,
        filter it, and convert (e.g. via median or sum) into a list of Images,
        then get the download URLs for those.

        Parameters
        ----------
        date_range: list of strings 'YYYY-MM-DD'.  Note that this will generally
                    be a sub-range of the overall date-range, as this function
                    is called in the loop over time slices.

        Returns
        -------
        url_list:  a list of URLs from which zipfiles can be downloaded from GEE.
        """
        region = get_region_string2(self.coords, self.region_size)
     
        start_date, end_date = date_range
        
        image_coll = ee.ImageCollection(self.collection_name)

        geom = ee.Geometry.Point(self.coords)

        dataset = image_coll.filterBounds(geom).filterDate(start_date, end_date)
        dataset_size = dataset.size().getInfo()

        if dataset_size == 0:
            logger.info("No images found in this date range, skipping.")
            log_msg = "WARN >>> No data found."
            return []
        # concrete class will do more filtering, and prepare Images for download
        image_list = self.prep_images(dataset)
        url_list = []
        for image in image_list:
            # get a URL from which we can download the resulting data
            try:
                url = image.getDownloadURL({"region": region, "scale": self.scale})
                url_list.append(url)
            except Exception as e:
                logger.info("Unable to get URL: {}".format(e))

            logging.info(
                f"OK   >>> Found {dataset.size().getInfo()}/{dataset_size} valid images after cloud filtering."
            )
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
        for download_url in download_urls:
            try:
                print("Downloading from URL: ", download_url)
                download_and_unzip(download_url, tempdir.name)
            except RuntimeError as e:
                return False
        logger.debug("{}: Wrote zipfiles to {}".format(self.name, tempdir.name))
        logger.info("{}: Will download to {}".format(self.name, download_location))
        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True

    def run(self):
        self.prepare_for_run()

        start_date, end_date = self.date_range
        
        date_ranges = slice_time_period(start_date, end_date, self.time_per_point)
        download_locations = []
        for date_range in date_ranges:
            mid_date = find_mid_period(date_range[0], date_range[1])
            location = self.join_path(self.output_location, mid_date, "RAW")
            logger.debug("{} Will check for existing files in {}".format(self.name, location))
            if not self.replace_existing_files and self.check_for_existing_files(
                location, self.num_files_per_point
            ):
                continue
            urls = self.prep_data(date_range)
            logger.debug(
                "{}: got URL {} for date range {}".format(self.name, urls, date_range)
            )
            downloaded_ok = self.download_data(urls, location)
            if downloaded_ok:
                self.run_status["succeeded"] += 1
                logger.info("{}: download succeeded for date range {}".format(self.name, date_range))
                download_locations.append(location)
            else:
                self.run_status["failed"] += 1
                logger.error("{}: download did not succeed for date range {}".format(self.name, date_range))
        self.is_finished = True
        return self.run_status


class NewDownloaderModule(BaseModule):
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

    def prep_data(self, date_range, composite_method="median"):

        start_date, end_date = date_range
        dates = (start_date, end_date)
        geom = ee.Geometry.Polygon(self.coords[0])
        point = ee.Geometry.Point(self.coords[1])
        
        image_coll = ee.ImageCollection(self.collection_name)

        dataset = image_coll.filterBounds(geom).filterDate(start_date, end_date)
        dataset_size = dataset.size().getInfo()

        if dataset_size == 0:
            logger.info("No images found in this date range, skipping.")
            log_msg = "WARN >>> No data found."
            return []
  
        # concrete class will do more filtering, and prepare Images for download
        logger.debug("Prepping images for download.")
        image_list = self.prep_images(dataset)
        url_list = []
        logger.debug("Getting image download URLs.")
        
        for image in image_list:
            # get a URL from which we can download the resulting data
            try:
                url = image.getDownloadURL({
                                    'region': geom,
                                    'scale': self.scale,
                                    'filePerBand': True
                                })
                logger.debug(f"Got URL: {url}.")
                url_list.append(url)
                #logger.info("Retrieved URL")
            except Exception as e:
                logger.info("Unable to get URL: {}".format(e))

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
        for download_url in download_urls:
            try:
                _, image_size = download_and_unzip(download_url, tempdir.name)
            except RuntimeError as e:
                return False
        if image_size <= 100:
            return False
        logger.debug("{}: Wrote zipfiles to {}".format(self.name, tempdir.name))
        logger.info("{}: Will download to {}".format(self.name, download_location))
        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True

    def run(self):
        self.prepare_for_run()
                
        start_date, end_date = self.date_range
        
        date_range = (start_date, end_date)
        mid_date = find_mid_period(start_date, end_date)
        location = self.join_path(self.output_location, start_date)
        
        logger.debug("{} Will check for existing files in {}".format(self.name, location))
        if not self.replace_existing_files and self.check_for_existing_files(
            location, self.num_files_per_point):
            return self.run_status
        
        #print(f"Downloading images for tile {os.path.basename(self.output_location)}")
        
        urls = self.prep_data(date_range, composite_method=self.composite_method)
        logger.debug(
            "{}: got URL {} for date range {}".format(self.name, urls, date_range))
        
        download_locations = []
        for attempt in range(10):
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
                os.rmdir(self.join_path(self.output_location, mid_date))
                pass
                
        self.is_finished = True
        return self.run_status

        
class PalsarDownloader(DownloaderModule):
    """
    Download precipitation and temperature data.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
            ("time_per_point", [str]),
            ("num_files_per_point", [int]),
        ]

    def set_default_parameters(self):
        """
        Set some defaults.  Note that these can be overriden, either
        by parent Sequence, or by calling configure() with a dict.
        """
        super().set_default_parameters()
        self.scale = 15
        self.region_size = 0.10
        self.num_files_per_point = 2

    def prep_images(self, dataset):
        """
        Take a dataset that has already been filtered by date and location,
        and combine into Images by summing (for precipitation) and taking
        average (for temperature).

        Parameters
        ----------
        dataset : ee.ImageCollection
            The ImageCollection of images filtered by location and date.

        Returns
        ----------
        image_list : list(ee.Image)
            List of Images to be downloaded
        """
        image_list = []
        H_band = dataset.select(self.H_band).median()
        image_list.append(H_band)
        V_band = dataset.select(self.V_band).median()
        image_list.append(V_band)

        return image_list


class Landsat8Downloader(DownloaderModule):
    """
    Download precipitation and temperature data.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
            ("time_per_point", [str]),
            ("num_files_per_point", [int]),
        ]

    def set_default_parameters(self):
        """
        Set some defaults.  Note that these can be overriden, either
        by parent Sequence, or by calling configure() with a dict.
        """
        super().set_default_parameters()
        self.scale = 30
        self.region_size = 0.10
        self.num_files_per_point = 11

    def prep_images(self, dataset):
        """
        Take a dataset that has already been filtered by date and location,
        and combine into Images by summing (for precipitation) and taking
        average (for temperature).

        Parameters
        ----------
        dataset : ee.ImageCollection
            The ImageCollection of images filtered by location and date.

        Returns
        ----------
        image_list : list(ee.Image)
            List of Images to be downloaded
        """
        # Apply cloud mask
        #dataset = apply_mask_cloud(dataset, self.collection_name, self.cloudy_pix_flag)
        # Take median
        image = dataset.median()
        
        image = rename_oli_l2(image)
        
        # Calculate NDVI
        image = add_NDVI(image, "Red", "NIR")
        image = add_NDWI(image, "NIR", "SWIR2")
        image = add_SAVI(image, "Red", "NIR")
        
        # select only RGB + NDVI bands to download
        bands_to_select = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "NDVI", "NDWI", "SAVI", "QA_PIXEL"]
        image = image.select(bands_to_select)
        return [image]


class WeatherDownloader(NewDownloaderModule):
    """
    Download precipitation and temperature data.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
            ("temperature_band", [list]),
            ("precipitation_band", [list]),
            ("time_per_point", [str]),
            ("num_files_per_point", [int]),
        ]

    def set_default_parameters(self):
        """
        Set some defaults.  Note that these can be overriden, either
        by parent Sequence, or by calling configure() with a dict.
        """
        super().set_default_parameters()
        self.num_files_per_point = 2

    def prep_images(self, dataset):
        """
        Take a dataset that has already been filtered by date and location,
        and combine into Images by summing (for precipitation) and taking
        average (for temperature).

        Parameters
        ----------
        dataset : ee.ImageCollection
            The ImageCollection of images filtered by location and date.

        Returns
        ----------
        image_list : list(ee.Image)
            List of Images to be downloaded
        """
        image_list = []
        image_weather = dataset.select(self.precipitation_band).median()
        image_list.append(image_weather)
        image_temp = dataset.select(self.temperature_band).median()
        image_list.append(image_temp)
        return image_list
    
class ModisDownloader(NewDownloaderModule):
    """
    Download precipitation and temperature data.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
            ("temperature_band", [list]),
            ("precipitation_band", [list]),
            ("time_per_point", [str]),
            ("num_files_per_point", [int]),
        ]

    def set_default_parameters(self):
        """
        Set some defaults.  Note that these can be overriden, either
        by parent Sequence, or by calling configure() with a dict.
        """
        super().set_default_parameters()
        self.num_files_per_point = 2

    def prep_images(self, dataset):
        """
        Take a dataset that has already been filtered by date and location,
        and combine into Images by summing (for precipitation) and taking
        average (for temperature).

        Parameters
        ----------
        dataset : ee.ImageCollection
            The ImageCollection of images filtered by location and date.

        Returns
        ----------
        image_list : list(ee.Image)
            List of Images to be downloaded
        """
        image_list = []
        image_weather = dataset.select(self.precipitation_band).median()
        image_list.append(image_weather)
        image_temp = dataset.select(self.temperature_band).median()
        image_list.append(image_temp)
        return image_list


class DroughtDownloader(DownloaderModule):
    """
    Download precipitation and temperature data.
    """

    def __init__(self, name=None):
        super().__init__(name)
        self.params += [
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
        self.num_files_per_point = 5

    def prep_images(self, dataset, date_range, poly):
        """
        Take a dataset that has already been filtered by date and location,
        and combine into Images by summing (for precipitation) and taking
        average (for temperature).

        Parameters
        ----------
        dataset : ee.ImageCollection
            The ImageCollection of images filtered by location and date.

        Returns
        ----------
        image_list : list(ee.Image)
            List of Images to be downloaded
        """
        image_list = []
        image_drought = dataset.select(self.bands).mean()
        image_list.append(image_drought)
        
        return image_list
    '''
    
'''class LandsatMosaicDownloaderModule(BaseModule):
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
            #self.output_location = output_location[0]
            self.output_location = os.path.join(output_location, (
                "gee_" + self.name
            ))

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

    def prep_data(self, date_range, priority_date):
        
        geom = ee.Geometry.Polygon(self.coords[0])
        point = ee.Geometry.Point(self.coords[1])
        
        start_date, end_date = date_range
        dates = (priority_date, start_date, end_date)
        
        etm_sr = ee.ImageCollection("LANDSAT/LE07/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        etm_pan = ee.ImageCollection("LANDSAT/LE07/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        oli_sr = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        oli_pan = ee.ImageCollection("LANDSAT/LC08/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        oli9_sr = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(point).filterDate(start_date, end_date)
        oli9_pan = ee.ImageCollection("LANDSAT/LC09/C02/T1_TOA").select(["B8"]).filterBounds(point).filterDate(start_date, end_date)
        
        etm_col = etm_sr.combine(etm_pan)
        etm_col = etm_col.map(prep_etm)
        oli_col = oli_sr.combine(oli_pan)
        oli_col = oli_col.map(prep_oli)
        oli9_col = oli9_sr.combine(oli9_pan)
        oli9_col = oli9_col.map(prep_oli)
        
        if start_date.year < 2013:
            col = etm_col.merge(oli_col).merge(oli9_col)
        else:
            col = oli_col.merge(oli9_col)
        
        logger.debug("Getting ImageCollection sizes.")
        etm_sr_size = etm_sr.size().getInfo()
        oli_sr_size = oli_sr.size().getInfo()
        oli9_sr_size = oli9_sr.size().getInfo()
        dataset_size = etm_sr_size + oli_sr_size + oli9_sr_size
        
        if dataset_size == 0:
            logger.info("No images found in this date range, skipping.")
            log_msg = "WARN >>> No data found."
            return []
        
        # concrete class will do more filtering, and prepare Images for download
        logger.debug("Prepping images for download.")
        image_list = self.prep_images(col, dates)
        url_list = []
        logger.debug("Getting image download URLs.")
        
        for image in image_list:
            # get a URL from which we can download the resulting data
            try:
                url = image.getDownloadURL({
                                    'region': geom,
                                    'scale': 15,
                                    'filePerBand': True
                                })
                logger.debug(f"Got URL: {url}.")
                url_list.append(url)
                #logger.info("Retrieved URL")
            except Exception as e:
                logger.info("Unable to get URL: {}".format(e))

            etm_sr_size = etm_sr.size().getInfo()
            oli_sr_size = oli_sr.size().getInfo()
            oli9_sr_size = oli9_sr.size().getInfo()
            filtered_dataset_size = etm_sr_size + oli_sr_size + oli9_sr_size
            
            logging.info(
                f"OK   >>> Found {filtered_dataset_size}/{dataset_size} valid images after cloud filtering."
            )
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
        for download_url in download_urls:
            try:
                _, image_size = download_and_unzip(download_url, tempdir.name)
            except RuntimeError as e:
                
                return False
        if image_size <= 100:
            return False
        logger.debug("{}: Wrote zipfiles to {}".format(self.name, tempdir.name))
        logger.info("{}: Will download to {}".format(self.name, download_location))
        self.copy_to_output_location(tempdir.name, download_location, [".tif"])
        return True

    def run(self):
        self.prepare_for_run()

        start_date, end_date = self.date_range
        priority_date = self.priority_date[0]
        
        date_range = (start_date, end_date)
        
        #mid_date = find_mid_period(date_range[0], date_range[1])
        location = self.join_path(self.output_location, priority_date)
        
        logger.debug("{} Will check for existing files in {}".format(self.name, location))
        if not self.replace_existing_files and self.check_for_existing_files(
            location, self.num_files_per_point):
            return self.run_status
        
        urls = self.prep_data(date_range, priority_date)
        logger.debug(
            "{}: got URL {} for date range {}".format(self.name, urls, date_range))
        
        download_locations = []
        for attempt in range(10):
            downloaded_ok = self.download_data(urls, location)
            if downloaded_ok:
                self.run_status["succeeded"] += 1
                logger.info("{}: download succeeded for date range {}".format(self.name, date_range))
                download_locations.append(location)
                with open(f"/{location.split("/")[0]}/{location.split("/")[1]}/{location.split("/")[2]}/downloaded.txt", "a") as f:
                    f.write(f"{location} SUCCEEDED on attempt: {attempt} \n")
                break
            
            elif attempt < 10:
                logger.error("Hit GEE's concurrency limit, sleeping before trying again.")
                time.sleep(1)
                continue
                
            else:
                self.run_status["failed"] += 1
                logger.error("{}: download did not succeed for date range {}".format(self.name, date_range))
                with open(f"/{location.split("/")[0]}/{location.split("/")[1]}/{location.split("/")[2]}/downloaded.txt", "a") as f:
                    f.write(f"{location} FAILED \n")
                os.rmdir(location)
                os.rmdir(self.join_path(self.output_location, datetime.strftime(priority_date, "%Y-%m-%d")))
                pass
                
        self.is_finished = True
        return self.run_status
    
class LandsatMosaicDownloader(LandsatMosaicDownloaderModule):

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
        self.num_files_per_point = 9
        self.scale = 15
        self.region_size = 0.10

    def prep_images(self, dataset, dates):
        
        # Sort the images in the dataset by their date
        
        priority_date, start_date, end_date = ee.Date(dates[0]), ee.Date(dates[1]), ee.Date(dates[2])
        
        # Filter the images by a date range around the priority date
        priority_images = dataset.filterDate(priority_date.advance(-1, 'month'), priority_date.advance(1, 'month'))

        # Add a new property to each image that represents the absolute difference between the image's date and the priority date
        def add_difference(image):
            difference = image.date().difference(priority_date, 'day').abs()
            return image.set('difference', difference)

        priority_images = priority_images.map(add_difference)

        # Sort the images by the new property
        priority_images = priority_images.sort('difference')
        
        # Take the first image
        priority_image = ee.Image(priority_images.first())
        
        # Filter the images before and after the priority date
        before_priority_images = dataset.filterDate(start_date, 
                                                    priority_date.advance(-1, 'day')).sort('system:time_start', False)
        after_priority_images = dataset.filterDate(priority_date.advance(1, 'day'), 
                                                   end_date).sort('system:time_start')

        # Add a new property to each image that represents its priority
        priority_image = priority_image.set('priority', 1)
        before_priority_images = before_priority_images.map(lambda image: image.set('priority', 3))
        after_priority_images = after_priority_images.map(lambda image: image.set('priority', 2))

        # Merge the collections
        merged_dataset = ee.ImageCollection([priority_image]) \
                                .merge(after_priority_images).merge(before_priority_images)

        # Sort the merged collection by the new property
        sorted_dataset = merged_dataset.sort('priority')
            
        image = sorted_dataset.median()
        #bands_to_select = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "Pan"]
        #images = [image.select([band]) for band in bands_to_select]
        #mage = image.select(bands_to_select)
        #print(image.select("Blue"))
        
        image_list = [image.select("Blue"), image.select("Green"), image.select("Red"), 
                      image.select("NIR"), image.select("SWIR1"), 
                      image.select("SWIR2"), image.select("Pan")]
        

        images = dataset.toList(dataset.size())
        masks = []
        for i in range(images.size().getInfo()):
            image = ee.Image(images.get(i)).select(['cloudMask']).rename([f'cloudMask{i}'])
            masks.append(image)
        
        image_list = image_list + masks

        return image_list'''