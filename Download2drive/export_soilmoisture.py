import ee
import google
credentials, project_id = google.auth.default()
print(f"Credentials: {credentials} \nProject ID: {project_id}")
#ee.Authenticate()
ee.Initialize(project="renearumlee")

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import google.auth

import os
import tqdm
import time
import pandas as pd
import geopandas as gpd
import multiprocessing as mp
import datetime
import warnings
import numpy as np


# Optionally, you can also suppress general DeprecationWarnings
warnings.filterwarnings("ignore", category=DeprecationWarning)

from multiprocessing import Pool
import glob
import json
import random

SCOPES = ["https://www.googleapis.com/auth/drive"]


def search_file():
    creds = None
    # The file token.json stores the user's access and refresh tokens, and is
    # created automatically when the authorization flow completes for the first
    # time.
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
            "/home/rene1337/RSCPH/gee_landsat_preprocessing_and_download/Download2drive/creds.json", SCOPES
        )
        
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    try:
        # create drive api client
        service = build("drive", "v3", credentials=creds)
        files = []
        page_token = None
        while True:
        # pylint: disable=maybe-no-member
            response = (
                service.files()
                .list(
                    q="name contains 'landsat'",
                    spaces="drive",
                    fields="nextPageToken, files(id, name)",
                    pageToken=page_token,
                )
                .execute()
            )
            #for file in tqdm.tqdm(response.get("files", [])):
                # Process change
                #print(f'Found file: {file.get("name")}, {file.get("id")}')
            files.extend(response.get("files", []))
            page_token = response.get("nextPageToken", None)
            if page_token is None:
                break

    except Exception as error:
        print(f"An error occurred: {error}")
        files = None

    return files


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

def getDates(grid,year):
    #print(grid[spheno].values)
    #print(grid[epheno].values)
    sdoy = julian_to_datetime(int(grid[spheno].values + backDay + 1), year)
    edoy = julian_to_datetime(int(grid[epheno].values + forwardDay), year)
    # print (sdoy,edoy)
    sdoy = julian_to_datetime(int(grid[sphenoD].values + backDayD), year) if grid[deci].values>10 else sdoy # restrict end of acquiring date to a year
    edoy = julian_to_datetime(int(grid[ephenoD].values + forwardDayD), year) if grid[deci].values>10 else edoy
    
    if sdoy > edoy:
        edoy = julian_to_datetime(int(grid[epheno].values + forwardDay), year+1)
        edoy = julian_to_datetime(int(grid[ephenoD].values + forwardDayD), year+1) if grid[deci].values>10 else edoy
    
    if sdoy > edoy:
        print(sdoy, edoy)
        
    # edoy = [364] if edoy[0]>=365 else edoy
    #startDate = datetime.datetime(year, 1, 1) + datetime.timedelta(sdoy[0])
    #endDate = datetime.datetime(year, 1, 1) + datetime.timedelta(edoy[0])
    # print (f'start date is: {startDate}, sdoy is: {int(sdoy[0])}, end date is: {endDate}, edoy is: {int(edoy[0])}')
    return datetime.datetime.strftime(sdoy.date(), "%Y-%m-%d"), datetime.datetime.strftime(edoy.date(), "%Y-%m-%d")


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
    pan = col.select(["Pan"]).median().multiply(65536).toUint16().rename("Pan_16")
    cloud_mask = masks.sum().toUint16().rename("cloud_mask")
    image = col.median().addBands([pan, cloud_mask]).select(["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "Pan_16", "cloud_mask"])
    
    return image

def build_vriable_dataset(image_col, start_date, end_date, geom): 
    col, band = image_col
    collection = ee.ImageCollection(col).filterBounds(geom).filterDate(start_date, end_date)
    image = collection.median().select(band)
    return image

def gen_random_str(length):
    import random
    import string
 
    # ascii_letters consist of alphabets for 'a' to 'z' and 'A' to 'Z'
    # digits consist of '0' to '9'
    characters = string.ascii_letters + string.digits
    generated_string = ''.join(random.choices(characters, k=length))
    
    return generated_string


if __name__ == "__main__":
    sahel_grid = "/mnt/sdc/tree_density_and_coverage/shapefiles/drylands/global_drylands_semiarid_arid_excluding_sahel_grid.geojson"
    drive_folder = "variable_download"
    qnap_dir = "/mnt/qnap"
    download_folder = f"{qnap_dir}/global_drylands_variable_download"
    browser_downloads = f"{qnap_dir}/global_drylands_variable_download"
    # config
    spheno = 'MidGreendown_1_mean'
    epheno = 'Greenup_1_mean'

    backDay = -5
    forwardDay = 10

    sphenoD = 'Senescence_1_mean'
    ephenoD = 'Greenup_1_mean'

    deci = 'DeciduousLC'
    backDayD = -5
    forwardDayD = -10

    startYear = 2015
    endYear = 2025
    cloudThred = 40

    years = list(range(startYear, endYear+1))

    allgrids = gpd.read_file(sahel_grid).dropna(subset=[spheno,epheno,sphenoD,ephenoD]).drop_duplicates(subset=['id'])
    allgrids.sort_values(by='id',inplace=True)
    grid_ids = allgrids['id'].to_list()

    
    while True:
    
        downloaded_files = glob.glob(f"{download_folder}/**/*.tif", recursive=True)
        downloaded_files = [os.path.basename(file) for file in downloaded_files]
        gee_files = search_file()
        downloaded_files.extend([os.path.basename(file) for file in glob.glob(f"{browser_downloads}/**/*.tif", recursive=True)])
        downloaded_files.extend([file.get("name") for file in gee_files])
        
        tasks = ee.data.listOperations()
        unfinished_tasks = [task["metadata"]["description"] for task in tasks if task["metadata"]["state"] == "PENDING" or task["metadata"]["state"] == "RUNNING"]
        unfinished_tasks = [f'{task}.tif' for task in unfinished_tasks]
        
        print(f"Unfinished tasks: {len(unfinished_tasks)}")
        
        downloaded_files.extend(unfinished_tasks)
        
        print(f"Downloaded files: {len(downloaded_files)}")
        
        max_exports = 2999
        max_per_folder = 49
        image_cols = [("NASA/SMAP/SPL3SMP_E/005", ["soil_moisture_am"]), ("ECMWF/ERA5_LAND/MONTHLY_AGGR", ["total_precipitation_sum"]), 
                            ("MODIS/061/MOD14A2", ["FireMask"]), ("ISRIC/SoilGrids250m/v20", ["wv0010_0-5cm", "wv0010_5-15cm", "wv0010_15-30cm", "wv0010_30-60cm", "wv0010_60-100cm", "wv0010_100-200cm"]), 
                            ("OpenLandMap/SOL/SOL_TEXTURE-CLASS_USDA-TT_M/v02", ["b0", "b10", "b30", "b60", "b100", "b200"])]
        
        for image_col in image_cols:
        
            for year in years:
                
                if len(unfinished_tasks) >= 500:
                    break
                
                export_count = 0
                folder_count = 0
                folder_name_count = 0
                
                for i in range(0,len(grid_ids)):
                    
                    gid = grid_ids[i]
                    grid = allgrids[allgrids['id']==gid]
                    start_date, end_date = getDates(grid, year)
                    poly = ee.Geometry.Polygon(json.loads(grid.to_json())['features'][0]['geometry']['coordinates'])
                    aoi = ee.Feature(poly).geometry()
                    aoiCentroid = ee.Feature(poly).centroid().geometry()
                    pathname = int(gid.split(',')[0])
                    rowname = int(gid.split(',')[1])
                    
                    image = build_vriable_dataset(image_col, start_date, end_date, aoi)
                    
                    filename = f'{image_col[0].replace("/", "_")}_{pathname+0:05}_{rowname+0:05}_{start_date.replace("-","_")}_{end_date.replace("-","_")}'
                
                    if f"{filename}.tif" in downloaded_files:
                        #print(f"Already downloaded: {filename}")
                        continue
                    
                    if folder_name_count == 0 and folder_count == 0:
                        export_drive_folder = f'{drive_folder}_{year}_{gen_random_str(12)}'
                    
                    if folder_count >= max_per_folder:
                        folder_count = 0
                        folder_name_count += 1
                        export_drive_folder = f'{drive_folder}_{year}_{gen_random_str(12)}'
                    
                    task=ee.batch.Export.image.toDrive(
                            image=image,
                            description=filename,
                            folder=export_drive_folder,
                            region=aoi.getInfo()["coordinates"],
                            scale=9000,
                            maxPixels=int(1e13),
                            crs='EPSG:4326')
                    
                    try:
                        task.start()
                        print("Exporting: ", filename)
                        
                        with open('submitted2drive.txt', "a") as f:
                            f.write(f"{filename}\n")
                        
                    except Exception as e:
                        print(f"Error: {e}.")
                        
                        break
                    
                    export_count += 1
                    folder_count += 1
                
        print("More than 500 tasks in queue - Sleeping for 1 hour.")
        time.sleep(60*60*1)

