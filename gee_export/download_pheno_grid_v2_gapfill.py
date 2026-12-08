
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
#silence geopandas warning
import warnings
warnings.filterwarnings("ignore", category=UserWarning)

import multiprocessing as mp
import datetime
import numpy as np
from shapely.geometry import Polygon
import glob

from multiprocessing import Pool

def process_tile(tile_path):
    #tile_path = os.path.join(shapefile_dir, tile)
    for shape in os.listdir(tile_path):
        tile = os.path.basename(tile_path)
        
        shape_path = os.path.join(tile_path, shape)
        
        gdf = gpd.read_file(shape_path)
        
        if len(gdf.index) == 0:
            continue
        
        gdf = gdf.dissolve()
        
        # Create a polygon from the bounds of the shapefile
        geometry = gdf.geometry.values[0]
        bounds = geometry.bounds

        # Calculate the side length of the square
        width = bounds[2] - bounds[0]
        height = bounds[3] - bounds[1]
        side_length = max(width, height)

        # Calculate the center of the bounds
        center_x = (bounds[0] + bounds[2]) / 2
        center_y = (bounds[1] + bounds[3]) / 2

        # Create the square polygon
        square_poly = [
            (center_x - side_length / 2, center_y - side_length / 2),
            (center_x + side_length / 2, center_y - side_length / 2),
            (center_x + side_length / 2, center_y + side_length / 2),
            (center_x - side_length / 2, center_y + side_length / 2),
            (center_x - side_length / 2, center_y - side_length / 2)
        ]

        centroid = [gdf.centroid.values[0].x, gdf.centroid.values[0].y]
        
        tile_id = tile.replace("coords_", "").replace("_Landsat", "")
        
        image_date = os.path.basename(shape_path) \
                        .replace(f"{tile}_", "") \
                        .replace("_image.gpkg", "").replace("_", "-")
        
        year, month, day = image_date.split("-")
        date_dt = datetime.datetime(int(year), int(month), int(day))
        start_date = (date_dt - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
        end_date = (date_dt + datetime.timedelta(days=150)).strftime("%Y-%m-%d")
        
        
        out_path = f"/mnt/sdc/Sahel_Landsat_l7_redo_mean_4/coords_{tile_id}_Landsat/{image_date}/coords_{tile_id}_Landsat_{image_date.replace('-', '_')}_image.tif"
        
        if os.path.exists(out_path):
            print(f"Image {out_path} already exists, skipping")
            continue
        
        #start_date = image_date
        #print(f"start Date: {start_date}")
        #print(f"Image Date: {image_date}")
        #print(f"End Date: {end_date}")
        
        config = data_collections["Landsat"]
        output_dir = "/mnt/sdc/Sahel_Landsat_l7_redo_mean_4"
        os.makedirs(output_dir, exist_ok=True)
        
        composite_method = "mean"
        
        vd = LandsatDownloader("Landsat")
        output_veg_location = os.path.join(output_dir, f"coords_{tile_id}_Landsat")
        output_location_type = "local"
        vd.set_parameters(config)
        vd.coords = (square_poly, centroid)
        date_range = (start_date, end_date)
        vd.date_range = date_range
        vd.priority_date = [image_date]
        vd.deciduous = 0.0
        vd.region_size = 1
        vd.set_output_location(output_veg_location)
        vd.output_location_type = output_location_type
        vd.composite_method = composite_method
        vd.num_files_per_point = 10
        vd.configure()
        #vd.run()
        
        try:
            vd.run()
            
        except Exception as e:
            print(f"Error: {e}")
            
        print("Finished downloading ", tile, year)


if __name__ == "__main__":
    
    shapefile_dir = "/mnt/sdd/shapefiles"
    tiles = glob.glob(f"{shapefile_dir}/*")
    
    #with Pool(2) as p:
    #    p.map(process_tile, tiles)
    
    for tile in tqdm.tqdm(tiles):
        process_tile(tile)
    
    print("Finished downloading all tiles")