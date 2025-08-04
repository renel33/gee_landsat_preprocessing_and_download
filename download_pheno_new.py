from re import T
import ee
import google
credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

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
import glob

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
    vd.configure()
    #print(vd)
    try:
        vd.run()
    except Exception as e:
        print(f"Error: {e}")


def preprocess_training(shapefile_path, ignore_overwrite=False, convert_julian=True):
    if not os.path.exists(shapefile_path.replace(".gpkg", f"_filtered.gpkg")) and ignore_overwrite is False:
        print("preprocessed shapefile does not exist, creating it now")
        
        master = gpd.read_file(shapefile_path)
        
        print(master.columns)
        
        
        utm = shapefile_path.split("/")[-1].split("_")[1]
        master = master[master["MidGreendown_1_mean"].notnull()]
        
        master["id"] = master.index
        master["utm"] = utm
        master["tile_id"] = master["id"].apply(lambda x: f"{x}_utm_{utm}") 
        master = master.to_crs("EPSG:4326")
        
        # check if column exisits
        if "acqdate" not in master.columns:
            print("acqdate column does not exist, creating it now")
            master["acqdate"] = master["ACQDATE"]
            master = master[master["acqdate"].notnull()]
            # drop AQCDATE column
            master.drop(columns=["ACQDATE"], inplace=True)
            
        master["Greenup_1_mean"] = master["Greenup_1_mean"].astype(int) + 365
        master = master[master["geometry"].is_empty == False]
        master = master.to_crs("EPSG:4326")

        if convert_julian:
            acqui_dates = [datetime.datetime.strptime(row["acqdate"][0:10], "%Y-%m-%d") for index, row in master.iterrows()]
        
            greenup = [julian_to_datetime(int(row["Greenup_1_mean"]), int(row["acqdate"][0:4])) for index, row in master.iterrows()]
            mid_greendown = [julian_to_datetime(int(row["MidGreendown_1_mean"]), int(row["acqdate"][0:4])) for index, row in master.iterrows()]
            dormancy = [julian_to_datetime(int(row["Dormancy_1_mean"]), int(row["acqdate"][0:4])) for index, row in master.iterrows()]
            senescence = [julian_to_datetime(int(row["Senescence_1_mean"]), int(row["acqdate"][0:4])) for index, row in master.iterrows()]
        
        else:
            greenup = master["Greenup_1_mean"].to_list()
            mid_greendown = master["MidGreendown_1_mean"].to_list()
            dormancy = master["Dormancy_1_mean"].to_list()
            senescence = master["Senescence_1_mean"].to_list()

        master["Greenup_1_mean"] = pd.to_datetime(greenup)
        master["MidGreendown_1_mean"] = pd.to_datetime(mid_greendown)
        master["Dormancy_1_mean"] = pd.to_datetime(dormancy)
        master["Senescence_1_mean"] = pd.to_datetime(senescence)
        master["acqdate"] = pd.to_datetime(acqui_dates)
        
        master = master.query('acqdate >= Senescence_1_mean')
        
        master["start_date"] = master["Dormancy_1_mean"] 
        master["priority_date"] = master["MidGreendown_1_mean"]
        master["end_date"] = master["Greenup_1_mean"]

        master.to_file(shapefile_path.replace(".gpkg", f"_filtered.gpkg"), driver="GPKG")

        points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        priority_dates = [datetime.datetime.strftime(row["priority_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        deciduous = master["DeciduousLC"].to_list()
        
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = master["tile_id"].to_list()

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
            
        print("loaded shapefile: ", shapefile_path.replace(".gpkg", f"_filtered.gpkg"))
            
        points_list = [row["geometry"].centroid.xy for index, row in master.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in master.iterrows()]

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        priority_dates = [datetime.datetime.strftime(row["priority_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in master.iterrows()]
        deciduous = master["DeciduousLC"].to_list()
        
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        # remove last 4 characters from every row in column
        
        master["tile_id"] = master["tile_id"].apply(lambda x: x[:-4])
        
        ids = master["tile_id"].to_list()

        try:
            assert len(points_list) == len(coordinates) == len(priority_dates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, start_dates, end_dates, priority_dates, coordinates, ids, deciduous)
        except Exception as e:
            print(f"Assertion failed with exception: {e}")
            return (None)


if __name__ == "__main__":
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/ls_downloading"
    run_name = "new_training_mean"
    files = sorted(glob.glob(f"{shapefile_path}/*.gpkg"))
    files = [file for file in files if not file.endswith("filtered.gpkg")]
    
    if not os.path.exists(f"/mnt/sdc/tree_density_and_coverage/shapefiles/ls_downloading/{run_name}_downloaded.txt"):
        with open(f"/mnt/sdc/tree_density_and_coverage/shapefiles/ls_downloading/{run_name}_downloaded.txt", "w") as f:
            f.write("")
    
    with open(f"/mnt/sdc/tree_density_and_coverage/shapefiles/ls_downloading/{run_name}_downloaded.txt", "r") as f:
        downloaded = f.readlines()
        downloaded = [line.strip() for line in downloaded]
        
    files = [file for file in files if file not in downloaded]
    files = ["/mnt/sdc/tree_density_and_coverage/shapefiles/ls_whole_sahel_downloading_3.gpkg"]
  
    
    for file in files:
        
        print("[INFO] Preprocessing training data", file)

        params = preprocess_training(file, ignore_overwrite=False, convert_julian=True)
        
        if params is not None:
            points_list, start_dates, end_dates, priority_dates, coordinates, ids, deciduous = params
        
        name = "ProcessAllCoordinates"
        
        num_processes = 39
        multiprocess = True
        config = data_collections["Landsat"]
        output_dir = "/mnt/sdd/ls_training_mean/utm_density" #utm_{}".format(file.split("_")[1])
        os.makedirs(output_dir, exist_ok=True)
    
        print("[INFO] Downloading imagery from GEE")

        #download_landsat_in_parallel(coordinates[0], points_list[0], ids[0], config, start_dates[0], end_dates[0], priority_dates[0], deciduous[0], output_dir, composite_method="median")
        
        if multiprocess:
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
                                    output_dir, "mean", ), callback=update)
                results.append(result)

            pool.close()
            pool.join()

            vds = [result.get() for result in results]
            
            with open(f"/mnt/sdc/tree_density_and_coverage/shapefiles/ls_downloading/{run_name}_downloaded.txt", "a") as f:
                f.write(f"{file} \n")
   