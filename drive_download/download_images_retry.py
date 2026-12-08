import ee
import google
credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

from pyveg.src.download_modules import LandsatMosaicDownloader
from pyveg.configs.collections import data_collections
import os
import tqdm
import time
import pandas as pd
import geopandas as gpd
import multiprocessing as mp
import datetime
import numpy as np

from multiprocessing import Pool
import glob

# download imagery
def download_landsat_mosaic_in_parallel(coords, point, id, config, start_date, end_date, priority_date, output_dir):
    vd = LandsatMosaicDownloader("Landsat")
    output_veg_location = os.path.join(output_dir,f"coords_{id}_Landsat")
    output_location_type = "local"
    vd.set_parameters(config)
    vd.coords = (coords, point)
    date_range = (start_date, end_date)
    vd.date_range = date_range
    vd.priority_date = [priority_date]
    vd.region_size = 1
    vd.set_output_location(output_veg_location)
    vd.output_location_type = output_location_type
    vd.configure()
    #print(vd)
    try:
        vd.run()
    except Exception as e:
        print(f"Error: {e}")


def preprocess_training(shapefile_path):

        master = gpd.read_file(shapefile_path)
        master = master[int(master["download_status"]) < 7]
            
        points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        priority_dates = [datetime.datetime.strftime(row["priority_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]

        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = master["id"].to_list()

        try:
            assert len(points_list) == len(coordinates) == len(priority_dates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, start_dates, end_dates, priority_dates, coordinates, ids)
        except Exception as e:
            print(f"Assertion failed with exception: {e}")
            return (None)

if __name__ == "__main__":
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/SAHEL_DOWNLOADING_SHAPES/"
    shapefile_fps = sorted(glob.glob(f"{shapefile_path}*download_status.gpkg"))
    for shp_fp in shapefile_fps:
    
        print("[INFO] Preprocessing training data", shapefile_path)
        params = preprocess_training(shapefile_path)
        
        if params is not None:
            points_list, start_dates, end_dates, priority_dates, coordinates, ids = params
        
        name = "ProcessAllCoordinates"
        num_processes = 100
        multiprocess = True
        config = data_collections["Landsat"]
        output_dir = "/mnt/sdd/Sahel_landsat"
        os.makedirs(output_dir, exist_ok=True)

        print("[INFO] Downloading imagery from GEE")
        #download_landsat_mosaic_in_parallel(coordinates[0], points_list[0], ids[0], config, start_dates[0], end_dates[0],priority_dates[0], output_dir)
        
        if multiprocess:
            pool = Pool(num_processes)
            pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
            
            def update(*a):
                pbar.update()
            
            results = []
            for i in range(pbar.total):
                
                result = pool.apply_async(download_landsat_mosaic_in_parallel, args=(coordinates[i], points_list[i], ids[i], config, start_dates[i], end_dates[i],priority_dates[i], output_dir,), callback=update)
                results.append(result)

            pool.close()
            pool.join()

            vds = [result.get() for result in results]
