from email.mime import image
import ee
import google
credentials, project_id = google.auth.default()
print(f"Credentials: {credentials} \nProject ID: {project_id}")
#ee.Authenticate()
ee.Initialize(project="renearumlee")

import os
import tqdm
import geopandas as gpd
import multiprocessing as mp
import datetime
import numpy as np
import tempfile
from shutil import copyfile
import subprocess
import requests
from zipfile import ZipFile, BadZipFile

import threading
from queue import Queue
from concurrent.futures import ThreadPoolExecutor
import time

if os.name == "posix":
    TMPDIR = "/tmp/"
else:
    TMPDIR = "%TMP%"

LOGFILE = os.path.join(TMPDIR, "failed_downloads.log")

queue_inputs = Queue(maxsize=1000)
queue_urls = Queue(maxsize=1000)

NUM_URL_WORKERS = 50

import glob
import json
import random

def copy_to_output_location(tmpdir, output_location, file_endings=[]):
        
            for root, dirs, files in os.walk(tmpdir):
                for filename in files:
                    if file_endings:
                        for ending in file_endings:
                            if filename.endswith(ending):
                            
                                copyfile(os.path.join(root,filename),
                                         output_location)
                           
                    else:
                        subprocess.run(
                            [
                                "cp",
                                "-r",
                                os.path.join(root, filename),
                                os.path.join(output_location, filename),
                            ]
                        )


def download_and_unzip(url, output_tmpdir):
    """
    Given a URL from GEE, download it (will be a zipfile) to
    a temporary directory, then extract archive to that same dir.
    Then find the base filename of the resulting .tif files (there
    should be one-file-per-band) and return that.

    Parameters
    ==========
    url: str, URL of zipfile on GEE server.
    output_tmpdir: str, full path of directory into which to unpack zipfile.

    Returns
    =======
    tif_filenames: list of strings, the full paths to unpacked tif files.
    """

    # GET the URL
    r = requests.get(url)
    #print("[INFO] File size: ", len(r.content))
    if not r.status_code == 200:
        raise RuntimeError(" HTTP Error {} getting download link {}".format(r.status_code,
                                                                            url))
    os.makedirs(output_tmpdir, exist_ok=True)
    output_zipfile = os.path.join(output_tmpdir, "gee.zip")
    with open(output_zipfile, "wb") as outfile:
        outfile.write(r.content)
    ## catch zipfile-related exceptions here, and if they arise,
    ## write the name of the zipfile and the url to a logfile
    try:
        with ZipFile(output_zipfile, "r") as zip_obj:
            zip_obj.extractall(path=output_tmpdir)
    except (BadZipFile):
        with open(LOGFILE, "a") as logfile:
            logfile.write(
                "{}: {} {}\n".format(str(datetime.datetime.now()), output_zipfile, url)
            )
        return None, None
    tif_files = [
        filename for filename in os.listdir(output_tmpdir) if filename.endswith(".tif")
    ]
    if len(tif_files) == 0:
        raise RuntimeError("No files extracted")

    # get the filename before the "Bx" band identifier
    tif_filebases = [tif_file.split(".")[0] for tif_file in tif_files]

    # get the unique list
    tif_filebases = set(tif_filebases)
    
    # prepend the directory name to each of the filebases
    tif_filenames = [
        os.path.join(output_tmpdir, tif_filebase) for tif_filebase in tif_filebases
    ]
    
    return tif_filenames, len(r.content)


def get_url(image, geom):
    try:
        url = image.getDownloadURL({
                            'region': geom,
                            'scale': 15,
                            'filePerBand': False
                        })
        
        #print("URL: ", url)
        return url
    
    except Exception as e:
        print(e)
        
        return None

def julian_to_datetime(julian_day, year):

    if julian_day > 365:
        julian_day = julian_day - 365
        year = year + 1
        base_date = datetime.datetime(year, 1, 1)
        target_date = base_date + datetime.timedelta(days=julian_day - 1)
        month = target_date.month
        day = target_date.day
    
        try:
            out_date = datetime.datetime(year, month, day)
        
        except Exception as e:
            print(f"Error: {e}")
            out_date = datetime.datetime(year, month, 14)

        return out_date
    
    else:
        base_date = datetime.datetime(year, 1, 1)
        
        target_date = base_date + datetime.timedelta(days=julian_day - 1)
        month = target_date.month
        day = target_date.day
        
        try:
            out_date = datetime.datetime(year, month, day)
        
        except Exception as e:
            print(f"Error: {e}")
            out_date = datetime.datetime(year, month, 14)
        
        return out_date


def getGridIds(aoiJSON):
  grids = gpd.read_file(aoiJSON)
  grids = grids.dropna(subset=[spheno,epheno,sphenoD,ephenoD])
  names = grids['id'].to_list()
  return names

def getGrid(gid):
    # africa 1 degree grids
    grids = gpd.read_file(gridZone)
    grids = grids.dropna(subset=[spheno,epheno,sphenoD,ephenoD])
    # select grid by its id
    grid = grids[grids['id']==gid]
    return grid

def getDates(grid, year):
    # Safely extract scalar values from grid
    spheno_val = grid[spheno].item()
    epheno_val = grid[epheno].item()
    sphenoD_val = grid[sphenoD].item()
    ephenoD_val = grid[ephenoD].item()
    deci_val = grid[deci].item()

    # Base dates
    sdoy = julian_to_datetime(int(spheno_val + backDay + 1), year)
    edoy = julian_to_datetime(int(epheno_val + forwardDay), year)

    # Update if deci > 10
    if deci_val > 10:
        sdoy = julian_to_datetime(int(sphenoD_val + backDayD), year)
        edoy = julian_to_datetime(int(ephenoD_val + forwardDayD), year)

    # Handle year-wrapping case
    if sdoy > edoy:
        edoy = julian_to_datetime(int(epheno_val + forwardDay), year + 1)
        if deci_val > 10:
            edoy = julian_to_datetime(int(ephenoD_val + forwardDayD), year + 1)

    # Optional: print if something still seems off
    if sdoy > edoy:
        print(f"⚠️ Unexpected date order: start = {sdoy}, end = {edoy}")

    return sdoy.strftime("%Y-%m-%d"), edoy.strftime("%Y-%m-%d")


coefficients = {
  "itcps": ee.Image.constant([-0.0095, -0.0016, -0.0022, -0.0021, -0.0030, 0.0029]).multiply(10000),
    "slopes": ee.Image.constant([0.9785, 0.9542, 0.9825, 1.0073, 1.0171, 0.9949])
}

def etm2oli(img):
  orig = img
  img = img.select(['Blue', 'Green', 'Red', 'NIR', 'SWIR1', 'SWIR2'])
  img = img.multiply(coefficients.get("slopes"))
  img = img.add(coefficients.get("itcps"))
  img = img.toUint16()
  img = img.addBands(orig.select(['Pan', 'QA_PIXEL', 'QA_RADSAT', 'cloudMask']))
  return img

def rename_oli(img):
  return (img.select(
      ee.List(['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'B8', 'QA_PIXEL', 'QA_RADSAT']),
      ee.List(['Blue', 'Green', 'Red', 'NIR','SWIR1', 'SWIR2', 'Pan','QA_PIXEL', 'QA_RADSAT'])))

def rename_oli_l2(img):
  return (img.select(
      ee.List(['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'QA_PIXEL', 'QA_RADSAT']),
      ee.List(['Blue', 'Green', 'Red', 'NIR','SWIR1', 'SWIR2','QA_PIXEL', 'QA_RADSAT'])))

# Define a function to get and rename bands of interest from ETM+.
def rename_etm(img):
  return (img.select(
      ee.List(['SR_B1', 'SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B7','B8', 'QA_PIXEL', 'QA_RADSAT']),
      ee.List(['Blue', 'Green', 'Red', 'NIR', 'SWIR1', 'SWIR2','Pan', 'QA_PIXEL', 'QA_RADSAT'])))

def applyScaleFactors(image):
  opticalBands = image.select('SR_B.').multiply(0.0000275).add(-0.2)
  return image.addBands(opticalBands, None, True)

def cfmask(image):
    qa = image.select('QA_PIXEL')
    qr = image.select('QA_RADSAT')
    #b, g, r, n, s1, p, s2 = 1 << 0, 1 << 1, 1 << 2, 1 << 3, 1 << 4, 1 << 5, 1 << 6, 1 << 8
    dilatedCloud = 1 << 1
    cloudsBitMask = 1 << 3
    cloudShadowBitMask = 1 << 4
    
    mask = qa.bitwiseAnd(cloudShadowBitMask).eq(0).And(qa.bitwiseAnd(cloudsBitMask).eq(0)).And(qr.bitwiseAnd(dilatedCloud).eq(0))
    mask = mask.And(qr.eq(0))
    image = image.updateMask(mask)
    invalid_mask = image.mask()
    invalid_pixels = invalid_mask
    image = image.addBands(invalid_pixels.select(["Pan"]).rename('cloudMask'))
    return image

# Define a function to prepare OLI images.
def prep_oli(img):
  orig = img
  #img = applyScaleFactors(img)
  img = rename_oli(img)
  img = cfmask(img)
  #img = img.toShort()
  img = img.set({"sensor": "L8"})
  img = img.copyProperties(orig, orig.propertyNames())
  return img


# Define a function to prepare TM/ETM+ images.
def prep_etm(img):
  orig = img
  #img = applyScaleFactors(img)
  img = rename_etm(img)
  img = cfmask(img)
  img = etm2oli(img)
  #img = img.toShort()
  img = img.set({"sensor": "L7"})
  img = img.copyProperties(orig, orig.propertyNames())
  return img

def build_landsat_collection(start_date, end_date, geom):

    etm_sr = ee.ImageCollection("LANDSAT/LE07/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
    etm_pan = ee.ImageCollection("LANDSAT/LE07/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
    oli_sr = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
    oli_pan = ee.ImageCollection("LANDSAT/LC08/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
    oli9_sr = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(geom).filterDate(start_date, end_date)
    oli9_pan = ee.ImageCollection("LANDSAT/LC09/C02/T1_TOA").select(["B8"]).filterBounds(geom).filterDate(start_date, end_date)
    
    #dem = ee.ImageCollection("COPERNICUS/DEM/GLO30").select("DEM").filterBounds(geom).first()
    
    etm_col = etm_sr.combine(etm_pan)
    etm_col = etm_col.map(prep_etm)
    oli_col = oli_sr.combine(oli_pan)
    oli_col = oli_col.map(prep_oli)
    oli9_col = oli9_sr.combine(oli9_pan)
    oli9_col = oli9_col.map(prep_oli)
    
    if datetime.datetime.strptime(start_date, "%Y-%m-%d").year < 2013:
        col = etm_col.merge(oli_col).merge(oli9_col)
    else:
        col = oli_col.merge(oli9_col)
    
    masks = col.select(["cloudMask"])
    masks = masks.map(lambda image: image.Not())
    #pan = col.select(["Pan"]).median().multiply(65536).toUint16().rename("Pan_16")
    cloud_mask = masks.sum().toUint16().rename("cloud_mask")
    image = col.reduce(ee.Reducer.percentile(ee.List([10, 25, 50, 75, 90])))
    pan = image.select(["Pan_p10", "Pan_p25", "Pan_p50", "Pan_p75", "Pan_p90"]).multiply(65536).toUint16().rename(
        ["Pan_p10_16", "Pan_p25_16", "Pan_p50_16", "Pan_p75_16", "Pan_p90_16"])
    image = image.addBands([pan, cloud_mask]).select(["Blue_p10", "Blue_p25", "Blue_p50", "Blue_p75", "Blue_p90",
                                                    "Green_p10", "Green_p25", "Green_p50", "Green_p75", "Green_p90",
                                                    "Red_p10", "Red_p25", "Red_p50", "Red_p75", "Red_p90",
                                                    "NIR_p10", "NIR_p25", "NIR_p50", "NIR_p75", "NIR_p90",
                                                    "SWIR1_p10", "SWIR1_p25", "SWIR1_p50", "SWIR1_p75", "SWIR1_p90",
                                                    "SWIR2_p10", "SWIR2_p25", "SWIR2_p50", "SWIR2_p75", "SWIR2_p90",
                                                    "Pan_p10_16", "Pan_p25_16", "Pan_p50_16", "Pan_p75_16", "Pan_p90_16", "cloud_mask"]).toUint16()
    
    return image


def process_landsat_collection(grid_id, allgrids, ee_coords):
    """
    Process Landsat collection for a given date range and geometry.
    
    Parameters:
    - start_date: str, start date in "YYYY-MM-DD" format.
    - end_date: str, end date in "YYYY-MM-DD" format.
    - geom: ee.Geometry, area of interest.
    
    Returns:
    - ee.Image, processed Landsat image.
    """
  
    grid = allgrids.loc[grid_id]
    year = grid['image_year']

    start_doy, end_doy = 1, 365

    start_date = datetime.datetime.strftime(datetime.datetime(year, 1, 1) + datetime.timedelta(days=start_doy - 1), "%Y-%m-%d")  # -1 so that doy 1 = Jan 1st
    end_date = datetime.datetime.strftime(datetime.datetime(year, 1, 1) + datetime.timedelta(days=end_doy), "%Y-%m-%d")

    poly = ee.Geometry.Polygon([ee_coords])
    aoi = ee.Feature(poly).geometry()

    image = build_landsat_collection(start_date, end_date, aoi)
 
    return image, aoi

def process_esa_collection(grid_id, ee_coords):
    """
    Process esa collection for a given date range and geometry.
    
    Parameters:
    - start_date: str, start date in "YYYY-MM-DD" format.
    - end_date: str, end date in "YYYY-MM-DD" format.
    - geom: ee.Geometry, area of interest.
    
    Returns:
    - ee.Image, processed Landsat image.
    """

    poly = ee.Geometry.Polygon([ee_coords])
    aoi = ee.Feature(poly).geometry()

    image = ee.ImageCollection('ESA/WorldCover/v200').first()

    return image, aoi



# Lock (optional: for printing or shared data)
print_lock = threading.Lock()

def url_generator():
    while True:
        item = queue_inputs.get()
        
        if item is None:
            queue_urls.put(None)  # Pass the sentinel along
            break
        
        image, aoi, out_path = item
        
        try:
            download_url = get_url(image, aoi)
            queue_urls.put((download_url, out_path))
            
        except Exception as e:
            with print_lock:
                print(f"❌ URL generation failed for {out_path}: {e}")
    
    
def downloader():
    while True:

        item = queue_urls.get()

        if item is None:
            print("🛑 Received stop signal. Exiting downloader.")
            break

        download_url, out_path = item

        try:
            with tempfile.TemporaryDirectory() as tempdir:
                download_and_unzip(download_url, tempdir)

                copy_to_output_location(tempdir, out_path, [".tif"])

            with print_lock:
                print(f"✅ Finished downloading {out_path}")
        except Exception as e:
            with print_lock:
                print(f"❌ Download failed for {out_path}: {e}")
        finally:
            queue_urls.task_done()


def populate_queue_with_inputs(unique_ids, downloaded_files, training_samples, allgrids, download_folder, num_url_workers):
    for uid in tqdm.tqdm(unique_ids):
        filename = uid
        out_path = f'{download_folder}/{filename}'

        if out_path in downloaded_files:
            #print(f"^-^ Already downloaded {filename}. Skipping...")
            continue

        try:
            
            grid_id, geom = training_samples[uid]

            geom_coords = list(geom.exterior.coords)  # List of (x, y) tuples
            ee_coords = [[x, y] for x, y in geom_coords] 
            
            #image, aoi = process_landsat_collection(grid_id, allgrids, ee_coords)
            image, aoi = process_esa_collection(grid_id, ee_coords)
            
            # Send to producer
            queue_inputs.put((image, aoi, out_path)) # Directly sends to url_queue inside producer()
            #print(f"Added {filename} to queue.")

        except Exception as e:
            print(f"❌ Failed to process UID {uid}: {e}")
            pass
        
    
    # Signal done
    for _ in range(num_url_workers):
        queue_inputs.put(None)


def get_urls_and_download_streaming(
    unique_ids, downloaded_files, training_samples, allgrids, download_folder,
    num_url_workers=20, num_url_downloaders=20
):
    print("🚀 Starting pipeline...")
    # Stage 1: Run the input queue population in a background thread
    input_thread = threading.Thread(
        target=populate_queue_with_inputs,
        args=(unique_ids, downloaded_files, training_samples, allgrids, download_folder, num_url_workers,)
    )
    input_thread.start()
    
    # Stage 2: URL producers (start NUM_URL_WORKERS threads)
    for _ in range(num_url_workers):
        threading.Thread(target=url_generator, daemon=True).start()

    print("🧵 Submitting downloader threads...")

    # Stage 3: Downloaders
    for _ in range(num_url_downloaders):
        threading.Thread(target=downloader, daemon=True).start()

    # Wait until all tasks are done
    queue_inputs.join()
    queue_urls.join()
    print("🎉 All downloads completed.")
    

if __name__ == "__main__":
    # training sample polygons (only geometry and ID)
    training_samples = "/nfs/Landsat/training_data/training_years/training_samples_filtered_no_overlap_800k.gpkg"
    
    # Degree grid with phenology
    grid = "/home/rene1337/RSCPH/PTTREEnet/shapes/full_grid_with_dates.geojson"

    qnap_dir = "/mnt/sdd"
    download_folder = "/nfs/Users/Rene/esa_patches"

    os.makedirs(download_folder, exist_ok=True)
    # config
    spheno = 'MidGreendown_1_mean'
    epheno = 'Dormancy_1_mean'

    backDay = -5
    forwardDay = 10

    sphenoD = 'Senescence_1_mean'
    ephenoD = 'Dormancy_1_mean'

    deci = 'DeciduousLC'
    backDayD = -5
    forwardDayD = -10

    allgrids = gpd.read_file(grid).dropna(subset=[spheno,epheno,sphenoD,ephenoD]).drop_duplicates(subset=['id'])
    training_samples = gpd.read_file(training_samples)
    # Explode multipolygons
    training_samples = training_samples.explode(ignore_index=True)

    
    allgrids["grid_id"] = allgrids["id"].apply(lambda x: f"{int(x.split(',')[0])+0:05}_{int(x.split(',')[1])+0:05}")

    #training_samples["grid_id"] = training_samples["id"].apply(lambda x: f"{int(x.split(',')[0])+0:05}_{int(x.split(',')[1])+0:05}")
    training_samples.sort_values(by='grid_id',inplace=True)
    
    unique_ids = training_samples['unique_id'].to_list()

    downloaded_files = set(glob.glob(f"{download_folder}/*.tif"))
    print(f"Downloaded files: {len(downloaded_files)}")

    uid_to_grid_id = dict(zip(training_samples['unique_id'], zip(training_samples['grid_id'], training_samples['geometry'])))
    allgrids_indexed = allgrids.set_index('grid_id')
    
    download_list = []

    get_urls_and_download_streaming(unique_ids, 
                                    downloaded_files, 
                                    uid_to_grid_id, 
                                    allgrids_indexed, 
                                    download_folder, 
                                    4, 20)
                                    
    print("All downloads completed.")