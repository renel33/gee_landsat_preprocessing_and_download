from tkinter import Y
from turtle import st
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
from shapely.geometry import Polygon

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

if __name__ == "__main__":
    
    locations = gpd.read_file("/mnt/sdb/sen_chm/chm_locations_v3.shp")
    locations = locations.to_crs("EPSG:4326")
    locations = locations[locations["id"].notnull()]

    for index, row in locations.iterrows():
       
        tile_id = row["id"]
        chm_id = row["location"].split("_")[0]
        start_date = datetime.datetime.strptime(row["start_date"], "%Y/%m/%d %H:%M:%S.%f").date()
        end_date = datetime.datetime.strptime(row["end_date"], "%Y/%m/%d %H:%M:%S.%f").date()
        
        greenup = julian_to_datetime(row["Greenup_1_"], start_date.year).date()
        
        if greenup < start_date:
            greenup = greenup + datetime.timedelta(days=365)
        
        start_date = datetime.datetime.strftime(end_date, "%Y-%m-%d")
        
        end_date = greenup
        
        end_date = datetime.datetime.strftime(end_date, "%Y-%m-%d")
        
        xs = row["geometry"].exterior.coords.xy[0]
        ys = row["geometry"].exterior.coords.xy[1]
        geom = [[x, y] for x, y in zip(xs, ys)]
        
        point = [row["geometry"].centroid.x, row["geometry"].centroid.y]
        
        config = data_collections["Landsat"]
        output_dir = "/mnt/sdd/Senegal_chm_landsat_v3"
        os.makedirs(output_dir, exist_ok=True)
        
        composite_method = "mean"
        
        vd = LandsatDownloader("Landsat")
        output_veg_location = os.path.join(output_dir, chm_id)
        output_location_type = "local"
        vd.set_parameters(config)
        vd.coords = (geom, point)
        date_range = (start_date, end_date)
        vd.date_range = date_range
        vd.priority_date = [start_date]
        vd.deciduous = 0.0
        vd.region_size = 1
        vd.set_output_location(output_veg_location)
        vd.output_location_type = output_location_type
        vd.composite_method = composite_method
        vd.num_files_per_point = 10
        vd.configure()


        vd.run()
        #print(vd)
        '''try:
            vd.run()
        except Exception as e:
            print(f"Error: {e}")
            '''
        
 

                                         
            
            
            
      
        

        
            
    