
import ee
import google
credentials, project_id = google.auth.default()
print(f"Credentials: {credentials} \nProject ID: {project_id}")
ee.Authenticate()
ee.Initialize(project="renearumlee")

from pyveg.src.download_modules import LandsatDownloader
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


# download imagery
def download_landsat_in_parallel(coords, point, id, config, start_date, end_date, priority_date, deciduous, output_dir, composite_method):
    vd = LandsatDownloader("Landsat")
    output_veg_location = os.path.join(output_dir,f"coords_{id}_Landsat")
    output_location_type = "local"
    vd.set_parameters(config)
    vd.coords = (coords, point)
    date_range = (start_date, end_date)
    vd.date_range = date_range
    vd.priority_date = [priority_date]
    vd.deciduous = deciduous
    vd.region_size = 1
    vd.set_output_location(output_veg_location)
    vd.output_location_type = output_location_type
    vd.composite_method = composite_method
    vd.num_files_per_point = 10
    vd.configure()
    
    #print(f"Downloading imagery for {id} for date {start_date} to {end_date}")
    
    try:
        vd.run()
    except Exception as e:
        print(f"Error: {e}")


def preprocess_training(shapefile_path, ids_to_filter=None, ignore_overwrite=False, convert_julian=True, change_year=True, buffer=False):
    if not os.path.exists(shapefile_path.replace(".gpkg", f"_filtered.gpkg")) and ignore_overwrite is False:
        print("preprocessed shapefile does not exist, creating it now")
        master = gpd.read_file(shapefile_path)
        master = master[master["Dormancy_1_mean"].notnull()]
        master["Greenup_1_mean"] = master["Greenup_1_mean"].astype(int) + 365
        master = master[master["geometry"].is_empty == False]
        master = master.to_crs("EPSG:4326")

        if convert_julian:
            greenup = [julian_to_datetime(int(row["Greenup_1_mean"]), datetime.datetime.strptime(row["acqdate"], "%Y-%m-%dT%H:%M:%S.%fZ").year) for index, row in master.iterrows()]
            mid_greendown = [julian_to_datetime(int(row["MidGreendown_1_mean"]), datetime.datetime.strptime(row["acqdate"], "%Y-%m-%dT%H:%M:%S.%fZ").year) for index, row in master.iterrows()]
            dormancy = [julian_to_datetime(int(row["Dormancy_1_mean"]), datetime.datetime.strptime(row["acqdate"], "%Y-%m-%dT%H:%M:%S.%fZ").year) for index, row in master.iterrows()]
            senescence = [julian_to_datetime(int(row["Senescence_1_mean"]), datetime.datetime.strptime(row["acqdate"], "%Y-%m-%dT%H:%M:%S.%fZ").year) for index, row in master.iterrows()]
        
        else:
            greenup = master["Greenup_1_mean"].to_list()
            mid_greendown = master["MidGreendown_1_mean"].to_list()
            dormancy = master["Dormancy_1_mean"].to_list()
            senescence = master["Senescence_1_mean"].to_list()

        master["Greenup_1_mean"] = pd.to_datetime(greenup)
        master["MidGreendown_1_mean"] = pd.to_datetime(mid_greendown)
        master["Dormancy_1_mean"] = pd.to_datetime(dormancy)
        master["Senescence_1_mean"] = pd.to_datetime(senescence)

        if change_year:
            master["MidGreendown_1_mean"] = master["MidGreendown_1_mean"].apply(lambda x: x.replace(year=year))
            master["Dormancy_1_mean"] = master["Dormancy_1_mean"].apply(lambda x: x.replace(year=year))
            master["Senescence_1_mean"] = master["Senescence_1_mean"].apply(lambda x: x.replace(year=year))

        master["start_date"] = master["Dormancy_1_mean"] 
        master["priority_date"] = master["MidGreendown_1_mean"]
        master["end_date"] = master["Greenup_1_mean"]
        
        master.to_file(shapefile_path.replace(".gpkg", f"_filtered.gpkg"), driver="GPKG")

        if ids_to_filter is not None:
            # Filter the GeoDataFrame
            master = master[master['id_column'].isin(ids_to_filter)]  # Replace 'id_column' with the actual column name containing IDs

        if buffer:
            master["geometry"] = master["geometry"].buffer(-0.08)
            
        points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        priority_dates = [datetime.datetime.strftime(row["priority_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        deciduous = master["DeciduousLC"].to_list()
        
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = master["id"].to_list()

        try:
            assert len(points_list) == len(coordinates) == len(priority_dates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, start_dates, end_dates, priority_dates, coordinates, ids, deciduous)
        except Exception as e:
            print(f"Assertion failed with exception: {e}")
            return (None)

    else:
        print("preprocessed shapefile exists, loading it now")
        if not shapefile_path.endswith(f"_filtered.gpkg"):
            master = gpd.read_file(shapefile_path.replace(".gpkg", f"_filtered.gpkg"))
        else:
            master = gpd.read_file(shapefile_path)
        
        if ids_to_filter is not None:
            # Filter the GeoDataFrame
            master = master[master['id_column'].isin(ids_to_filter)]  # Replace 'id_column' with the actual column name containing IDs
        
        if buffer:
            master["geometry"] = master["geometry"].buffer(-0.05)
            
        points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        priority_dates = [datetime.datetime.strftime(row["priority_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        deciduous = master["DeciduousLC"].to_list()
        
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = master["id"].to_list()

        try:
            assert len(points_list) == len(coordinates) == len(priority_dates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, start_dates, end_dates, priority_dates, coordinates, ids, deciduous)
        except Exception as e:
            print(f"Assertion failed with exception: {e}")
            return (None)

if __name__ == "__main__":
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/sahel_downloader/sahel_gee_download_only_semi_arid_final.gpkg"
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/nasa_validation/all_tiles_phen_clean.gpkg"
    
    print("[INFO] Preprocessing training data", shapefile_path)
    params = preprocess_training(shapefile_path, 
                                    ignore_overwrite=False, 
                                    convert_julian=True, 
                                    change_year=False, 
                                    buffer=False)
    
    if params is not None:
        points_list, start_dates, end_dates, priority_dates, coordinates, ids, deciduous = params
    
    name = "ProcessAllCoordinates"
    num_processes = 5
    multiprocess = True
    test = False
    repeat_download = True
    config = data_collections["Landsat"]
    output_dir = "/mnt/qnap/nasa_valid_ls"
    os.makedirs(output_dir, exist_ok=True)

    print("[INFO] Downloading imagery from GEE")
    
    if test:
        download_landsat_in_parallel(coordinates[0], 
                                        points_list[0], 
                                        ids[0], 
                                        config, 
                                        start_dates[0], 
                                        end_dates[0], 
                                        priority_dates[0],
                                        deciduous[0], 
                                        output_dir, 
                                        composite_method="mean")
    
    if not multiprocess and not test:
        for i in tqdm.tqdm(range(len(points_list))):
            download_landsat_in_parallel(coordinates[i], 
                                            points_list[i], 
                                            ids[i], 
                                            config,
                                            start_dates[i],
                                            end_dates[i],
                                            priority_dates[i],
                                            deciduous[i],
                                            output_dir, 
                                            "mean")
    
    if multiprocess and not test:
        pool = Pool(num_processes)
        pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
        
        def update(*a):
            pbar.update()
        
        results = []
        for i in range(pbar.total):
            
            result = pool.apply_async(download_landsat_in_parallel, 
                                args=(coordinates[i], points_list[i], 
                                ids[i], config, start_dates[i], 
                                end_dates[i], priority_dates[i],
                                deciduous[i],
                                output_dir, "median", ), callback=update)
            results.append(result)

        pool.close()
        pool.join()

        vds = [result.get() for result in results]

    
    if repeat_download:
        
        pool = Pool(num_processes)
        pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
        
        def update(*a):
            pbar.update()
        
        results = []
        for i in range(pbar.total):
            
            result = pool.apply_async(download_landsat_in_parallel, 
                                args=(coordinates[i], points_list[i], 
                                ids[i], config, start_dates[i], 
                                end_dates[i], priority_dates[i],
                                deciduous[i],
                                output_dir, "outlier_mean", ), callback=update)
            results.append(result)

        pool.close()
        pool.join()

        vds = [result.get() for result in results]
            
