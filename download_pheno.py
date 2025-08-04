import ee
import google
credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

from pyveg.src.download_modules import LandsatDownloader, PalsarDownloader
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


def julian_to_datetime(julian_day, acqdate):
    acqdate = datetime.datetime.strptime(acqdate, '%Y-%m-%d')
    year = acqdate.year
    
    base_date = datetime.datetime(year, 1, 1)
    
    target_date = base_date + datetime.timedelta(days=julian_day - 1)
    month = target_date.month
    day = target_date.day
    
    try:
        out_date = datetime.datetime(year, month, day)
    
    except Exception as e:
        print(f"Error: {e}")
        out_date = datetime.datetime(year, month, 14)
    
    if acqdate.month in [1, 2, 3, 4, 5]:
        if out_date.month in [8, 9, 10, 11, 12]:
            out_date = out_date - datetime.timedelta(days=365)
    elif acqdate.month in [6, 7, 8, 9, 10, 11, 12]:
        if out_date.month in [1, 2, 3, 4, 5]:
            out_date = out_date + datetime.timedelta(days=365)
    return out_date


# download imagery
def download_vegetation_in_parallel(coords, point, id, config, acqui_date, start_date, end_date, output_dir):
    vd = LandsatDownloader("Landsat")
    output_veg_location = os.path.join(output_dir,f"coords_{id}_Landsat")
    output_location_type = "local"
    vd.set_parameters(config)
    vd.coords = (coords, point)
    date_range = (start_date, end_date)
    vd.acqui_date = [acqui_date]
    vd.date_range = date_range
    vd.region_size = 0.10
    vd.set_output_location(output_veg_location)
    vd.output_location_type = output_location_type
    vd.configure()
    #print(vd)
    try:
        vd.run()
    except Exception as e:
        print(f"Error: {e}")


# download imagery
def download_sar_in_parallel(coords, id, config, date_range, output_dir):
    vd = PalsarDownloader("Palsar")
    output_veg_location = os.path.join(output_dir,f"coords_{id}_Landsat")
    output_location_type = "local"
    vd.set_parameters(config)
    vd.coords = coords
    vd.date_range = date_range
    vd.region_size = 0.10
    vd.set_output_location(output_veg_location)
    vd.output_location_type = output_location_type
    vd.configure()
    print(vd)
    vd.run()


def preprocess_training(shapefile_path, overwrite=False):
    if not os.path.exists(shapefile_path.replace(".gpkg", "_filtered.gpkg")) or overwrite is True:
        print("preprocessed shapefile does not exist, creating it now")
        master = gpd.read_file(shapefile_path)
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
        
        acqui_dates = [datetime.datetime.strptime(row["acqdate"][0:10], "%Y-%m-%d") for index, row in master.iterrows()]
        mid_greendown = [julian_to_datetime(int(row["MidGreendown_1_mean"]), row["acqdate"][0:10]) for index, row in master.iterrows()]
        dormancy = [julian_to_datetime(int(row["Dormancy_1_mean"]), row["acqdate"][0:10]) for index, row in master.iterrows()]
        senescence = [julian_to_datetime(int(row["Senescence_1_mean"]), row["acqdate"][0:10]) for index, row in master.iterrows()]

        master["MidGreendown_1_mean"] = pd.to_datetime(mid_greendown)
        master["Dormancy_1_mean"] = pd.to_datetime(dormancy)
        master["Senescence_1_mean"] = pd.to_datetime(senescence)
        master["acqdate"] = pd.to_datetime(acqui_dates)
        
        filtered_1 = master[master["acqdate"] <= master["Dormancy_1_mean"]]
        filtered_2 = filtered_1[filtered_1["acqdate"] >= filtered_1["Senescence_1_mean"]]
        
        filtered_2.loc[filtered_2["acqdate"] > filtered_2["MidGreendown_1_mean"], "start_date"] = filtered_2["MidGreendown_1_mean"]
        filtered_2.loc[filtered_2["acqdate"] < filtered_2["MidGreendown_1_mean"], "start_date"] = filtered_2["MidGreendown_1_mean"]
        filtered_2["end_date"] = filtered_2["Dormancy_1_mean"]
        
        #iltered_2.to_file(shapefile_path.replace(".gpkg", "_filtered.gpkg"), driver="GPKG")
        
        points_list = [row["geometry"].centroid.xy for index, row in filtered_2.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in filtered_2.iterrows()]
        acqui_dates = [row["acqdate"] for index, row in filtered_2.iterrows()]

        filtered_2['start_date'] = np.where(filtered_2['acqdate'] > filtered_2['MidGreendown_1_mean'], filtered_2['MidGreendown_1_mean'], filtered_2['Senescence_1_mean'])
        filtered_2["end_date"] = filtered_2["Dormancy_1_mean"].dropna()
        
        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in filtered_2.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in filtered_2.iterrows()]
   
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = filtered_2["tile_id"].to_list()

        try:
            assert len(points_list) == len(acqui_dates) == len(coordinates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, acqui_dates, start_dates, end_dates, coordinates, ids)
        except Exception as e:
            print(f"Assertion failed with excpetion: {e}")
            return (None)
    
    else:
        print("preprocessed shapefile exists, loading it now")
        if not shapefile_path.endswith("_filtered.gpkg"):
            filtered_2 = gpd.read_file(shapefile_path.replace(".gpkg", "_filtered.gpkg"))
        else:
            filtered_2 = gpd.read_file(shapefile_path)
        points_list = [row["geometry"].centroid.xy for index, row in filtered_2.iterrows()]
        points_list = [list(zip(point[0], point[1])) for point in points_list]
        points_list = [[point[0][0], point[0][1]] for point in points_list]
        coords_list = [row["geometry"].exterior.coords.xy for index, row in filtered_2.iterrows()]
        acqui_dates = [row["acqdate"] for index, row in filtered_2.iterrows()]
        
        filtered_2['start_date'] = np.where(filtered_2['acqdate'] > filtered_2['MidGreendown_1_mean'], filtered_2['MidGreendown_1_mean'], filtered_2['Senescence_1_mean'])
        filtered_2["end_date"] = filtered_2["Dormancy_1_mean"].dropna()

        start_dates = [datetime.datetime.strftime(row["start_date"].date(), "%Y-%m-%d") for index, row in filtered_2.iterrows()]
        end_dates = [datetime.datetime.strftime(row["end_date"].date(), "%Y-%m-%d") for index, row in filtered_2.iterrows()]
    
        coordinates = [list(zip(polygon[0], polygon[1])) for polygon in coords_list]
        ids = filtered_2["tile_id"].to_list()

        try:
            assert len(points_list) == len(acqui_dates) == len(coordinates) == len(ids) == len(end_dates) == len(start_dates)
            return (points_list, acqui_dates, start_dates, end_dates, coordinates, ids)
        except Exception as e:
            print(f"Assertion failed with excpetion: {e}")
            return (None)
    
    
if __name__ == "__main__":
    shapefile_path = "/mnt/sdc/tree_density_and_coverage/shapefiles/final"
    files = sorted(os.listdir(shapefile_path))
    
    for file in files:
        shapefile = os.path.join(shapefile_path, file)
        print("[INFO] Preprocessing training data", shapefile)
        params = preprocess_training(shapefile, overwrite=True)
        
        if params is not None:
            points_list, acqui_dates, start_dates, end_dates, coordinates, ids = params
        
        name = "ProcessAllCoordinates"
        num_processes = 39
        multiprocess = True
        config = data_collections["Landsat"]
        output_dir = "/mnt/sda/new_pheno_ls_training/utm_{}".format(file.split("_")[1])
        os.makedirs(output_dir, exist_ok=True)
    
        print("[INFO] Downloading imagery from GEE")

        if multiprocess:
            pool = Pool(num_processes)
            pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
            
            def update(*a):
                pbar.update()
            
            results = []
            for i in range(pbar.total):
                
                result = pool.apply_async(download_vegetation_in_parallel, args=(coordinates[i], points_list[i], ids[i], config, acqui_dates[i], start_dates[i], end_dates[i], output_dir,), callback=update)
                results.append(result)

            pool.close()
            pool.join()

            vds = [result.get() for result in results]
   