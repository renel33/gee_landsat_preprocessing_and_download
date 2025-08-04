from re import T
import ee
import google
from regex import F
credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

from pyveg.src.download_modules import WeatherDownloader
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


# download imagery
def download_weather_in_parallel(coords, point, id, config, start_date, end_date, output_dir, composite_method):
    vd = WeatherDownloader("ERA5")
    output_veg_location = os.path.join(output_dir,f"coords_{id}_ERA5")
    output_location_type = "local"
    vd.set_parameters(config)
    vd.coords = (coords, point)
    date_range = (start_date, end_date)
    vd.date_range = date_range
    vd.region_size = 1.0
    vd.scale = 1000
    vd.set_output_location(output_veg_location)
    vd.output_location_type = output_location_type
    vd.composite_method = composite_method
    vd.configure()
    vd.run()
    

def preprocess_training(shapefile_path):
    master = gpd.read_file(shapefile_path)
    master = master.to_crs("EPSG:4326")
    
    points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
    points_list = [list(zip(point[0], point[1])) for point in points_list]
    points_list = [[point[0][0], point[0][1]] for point in points_list]
    coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]
    
    coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
    ids = master["id"].to_list()

    try:
        assert len(points_list) == len(coordinates) == len(ids)
        return (points_list, coordinates, ids)
    except Exception as e:
        print(f"Assertion failed with exception: {e}")
        return (None)


if __name__ == "__main__":
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/drylands/maradi_tiles_full_season.gpkg"
    
    #  Create datetime date range
    date_range = pd.date_range(start="1999-01-01", end="2025-01-01", freq="M")
    
    for i in tqdm.tqdm(range(len(date_range) - 1)):
        print(f"Downloading for date range {date_range[i]}", flush=True)
        start_date = date_range[i]
        end_date = date_range[i + 1]
        start_date = datetime.datetime.strftime(start_date.date(), "%Y-%m-%d")
        end_date = datetime.datetime.strftime(end_date.date(), "%Y-%m-%d")
        params = preprocess_training(shapefile_path)
        
        if params is not None:
            points_list, coordinates, ids = params
        
        name = "ProcessAllCoordinates"
        num_processes = 30
        multiprocess = True
        test = False
        config = data_collections["ERA5"]
        output_dir = "/mnt/sda/maradi_landsat_full_season_overlapping"
        os.makedirs(output_dir, exist_ok=True)

        print("[INFO] Downloading imagery from GEE")
        
        if test:
            download_weather_in_parallel(coordinates[0], points_list[0], ids[0], config, start_date, end_date, output_dir, composite_method="median")
        
        if not multiprocess and not test:
            for i in tqdm.tqdm(range(len(points_list))):
                download_weather_in_parallel(coordinates[i], points_list[i], ids[i], config, start_date, end_date, output_dir, composite_method="median")
        
        if multiprocess and not test:
            pool = Pool(num_processes)
            pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
            
            def update(*a):
                pbar.update()
            
            results = []
            for i in range(pbar.total):
                
                result = pool.apply_async(download_weather_in_parallel, 
                                    args=(coordinates[i], points_list[i], 
                                    ids[i], config, start_date, 
                                    end_date, output_dir, "median", ), callback=update)
                results.append(result)

            pool.close()
            pool.join()

            vds = [result.get() for result in results]

            
