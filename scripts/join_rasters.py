import rasterio
import numpy as np
import matplotlib.pyplot as plt
import os
import glob
import pandas as pd
import tqdm
import datetime
from rasterio.merge import merge
import multiprocessing as mp


def get_middle_date(start_date='1999-11-30', end_date='2023-12-01'):
    date_range = pd.date_range(start=start_date, end=end_date, freq='3m')
    oneday = datetime.timedelta(days=1)
    date_range = [date + oneday for date in date_range]
    middle_dates = []
    for i, date in enumerate(date_range):
        date0 = date_range[i]
        if i < len(date_range) - 1:
            date1 = date_range[i+1]
            middle_date = date0 + (date1 - date0)/2
            middle_dates.append(str(middle_date.date()))

    return middle_dates


def concat_cloudmasks_mp(coord):
    if coord != "merged":
        for gee in os.listdir(os.path.join(input_path, coord)):
            for date in tqdm.tqdm(os.listdir(os.path.join(input_path, coord, gee)), desc=f"Processing masks in {coord} {gee}"):
                for file in os.listdir(os.path.join(input_path, coord, gee, date)):
                    masks = []
                    
                    if "cloud_mask.tif" in os.listdir(os.path.join(input_path, coord, gee, date, file)):
                        print(f"Skipping {os.path.join(input_path, coord, gee, date, file)}")
                        break
                    
                    for rst in os.listdir(os.path.join(input_path, coord, gee, date, file)):
                        
                        if "cloudMask" in rst:
                            with rasterio.open(os.path.join(input_path, coord, gee, date, file, rst)) as src:
                                out_meta = src.meta.copy()
                                mask = src.read()
                                mask = ~mask.astype(bool)
                                masks.append(mask)
                        
                
                    if not len(masks) == 0:
                        min_width = min([m.shape[1] for m in masks])
                        min_height = min([m.shape[2] for m in masks])
                        
                        masks = [m[:,:min_width, :min_height] for m in masks]
                        masks = np.concatenate(masks, axis=0)
                        mask = masks.sum(axis=0)
                        out_meta.update({"count": 1, "dtype": "uint8", "nodata": 0, "width": min_height, "height": min_width})
                        
                        with rasterio.open(os.path.join(input_path, coord, gee, date, file, "cloud_mask.tif"), "w", **out_meta) as out:
                            out.write(mask.astype("uint8"), 1)


def get_images_per_quarter(band, middle_dates, input_path):
        date_tiles = {}
        for date in tqdm.tqdm(middle_dates):
            tiles_per_date = []
            for coord in os.listdir(input_path):
                if os.path.exists(os.path.join(input_path, coord, "gee_Landsat", date, "RAW")):
                    for file in os.listdir(os.path.join(input_path, coord, "gee_Landsat", date, "RAW")):
                        if file.endswith(f"{band}.tif"):
                            tiles_per_date.append(os.path.join(input_path, coord, "gee_Landsat", date, "RAW", file))
            date_tiles[date] = tiles_per_date
        return date_tiles


def merge_tiles(date_tiles, output_path, band):
    for date in tqdm.tqdm(list(date_tiles.keys())):
        
        if not os.path.exists(f'{output_path}/{band}_{date}_mosaic.tif'):
            
            rasters = [rasterio.open(tile) for tile in date_tiles.get(date)]
            
            if len(rasters) >= 0:

                mosaic, out_trans = merge(rasters)
                
                # Assuming 'out_meta' is the metadata of one of your rasters
                out_meta = rasters[0].meta.copy()

                # Update the metadata to reflect the new shape
                out_meta.update({"driver": "GTiff",
                                "height": mosaic.shape[1],
                                "width": mosaic.shape[2],
                                "transform": out_trans})

                # Write the mosaic raster to a new file
                with rasterio.open(f'{output_path}/{band}_{date}_mosaic.tif', 'w', **out_meta) as dest:
                    dest.write(mosaic)
            else:
                pass
            
        else:
            print(f"Skipping {band}_{date}_mosaic.tif")
                
        

if __name__ == "__main__":
    input_path = "/mnt/sdc/landsat_senegal_data"
    output_path = "/mnt/sdc/landsat_senegal_data/merged"
    os.makedirs(output_path, exist_ok=True)
    
    coords = sorted(os.listdir(input_path))
    num_processes = 32
    pool = mp.Pool(num_processes)
    pbar = tqdm.tqdm(total=len(coords), desc="Downloading imagery from GEE")
    
    def update(*a):
        pbar.update()
    
    results = []
    for i in range(pbar.total):
        
        result = pool.apply_async(concat_cloudmasks_mp, args=(coords[i], ), callback=update)
        results.append(result)

    pool.close()
    pool.join()

    [result.get() for result in results]