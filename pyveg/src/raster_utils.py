import rasterio
import os
import numpy as np
from scipy import ndimage
import glob
import tqdm
import pickle
import shutil
import geopandas as gpd


def create_training_raster(raster_dir):
    raster_files = glob.glob(f"{raster_dir}/*.tif")
    
    blue_fp = [file for file in raster_files if "Blue" in file]
    green_fp = [file for file in raster_files if "Green" in file]
    red_fp = [file for file in raster_files if "Red" in file]
    nir_fp = [file for file in raster_files if "NIR" in file]
    swir1_fp = [file for file in raster_files if "SWIR1" in file]
    swir2_fp = [file for file in raster_files if "SWIR2" in file]
    pan_fp = [file for file in raster_files if "Pan" in file]
    cloud_fp = [file for file in raster_files if "cloud" in file]
    
    raster_files = blue_fp + green_fp + red_fp + nir_fp + swir1_fp + swir2_fp + pan_fp + cloud_fp
    
    try:
        assert len(raster_files) == 8
        
    except AssertionError as e:
        print(f"Error: {e}")
        return
    
    try:
        image_bands = [rasterio.open(raster).read() for raster in raster_files]
        with rasterio.open(raster_files[0]) as src:
            out_meta = src.meta.copy()
    except Exception as e:
        print(f"Failed to open bands: {e}")
        return
    
    try:
        image_raster = np.concatenate(image_bands, axis=0)
    except ValueError as e:
        min_width = min(array.shape[2] for array in image_bands if array.shape[2] > 0)
        min_height = min(array.shape[1] for array in image_bands if array.shape[1] > 0)
        image_bands = [array[:, :min_height, :min_width] for array in image_bands]
        image_raster = np.concatenate(image_bands, axis=0)
    
    try:
    
        out_meta.update({"count": image_raster.shape[0], "nodata": 0, "dtype": "uint16", "width": image_raster.shape[2], "height": image_raster.shape[1]})
        
        tile, date = raster_dir.split("/")[-2:]
        
        with rasterio.open(f"{raster_dir}/{tile}_{date.replace('-', '_')}_image.tif", "w", **out_meta) as out:
            out.write(image_raster)
            
        for file in raster_files:
            os.remove(file)
    
    except Exception as e:
        print(f"Error: {e}")
        return
    
if __name__ == "__main__":
    raster_dir = "/mnt/sdd/maradi_mean_outlier_test_1/coords_7_14_6_Landsat/2023-12-16"
    create_training_raster(raster_dir)