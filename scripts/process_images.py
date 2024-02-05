import rasterio
import numpy as np
import matplotlib.pyplot as plt
import os
import glob
import pandas as pd
import tqdm


def concat_cloudmasks(input_path):
    for coord in tqdm.tqdm(os.listdir(input_path), desc="Processing coordinates"):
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
                            

if __name__ == "__main__":
    input_path = "/mnt/sdc/landsat_senegal_data"
    concat_cloudmasks(input_path)