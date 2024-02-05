from tabnanny import verbose
import rasterio
import pandas as pd
import geopandas as gpd
import datetime
import os
from rasterio.windows import from_bounds
import numpy as np
import matplotlib.pyplot as plt
import tqdm
import warnings
warnings.filterwarnings('ignore')
import pickle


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


def window_from_extent(xmin, xmax, ymin, ymax, aff):
    col_start, row_start = ~aff * (xmin, ymax)
    col_stop, row_stop = ~aff * (xmax, ymin)
    return ((int(row_start), int(row_stop)), (int(col_start), int(col_stop)))


def cut_raster_to_date(in_dir, out_path, shape, band):
    for index, row in tqdm.tqdm(shape.iterrows(), total=len(shape.index)):
        if row.geometry is None:
                continue
            
        for file in sorted(os.listdir(os.path.join(in_dir, band))):

            if file.endswith(".tif"):

                if band == "cloud_mask_reprojected_uint16":
                    date = datetime.datetime.strptime(file.split('_')[2], "%Y-%m-%d").date()
                else:
                    date = datetime.datetime.strptime(file.split('_')[1], "%Y-%m-%d").date()

                lower_date = date - datetime.timedelta(days=45)
                upper_date = date + datetime.timedelta(days=45)
                
                if datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date() >= lower_date and datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date() <= upper_date:
                    
                    with rasterio.open(f"{in_dir}/{band}/{file}") as src:
                        out_meta = src.meta.copy()
                        width, height = src.width, src.height
                        
                        xmin, ymin, xmax, ymax = row.geometry.bounds
                        if not os.path.exists(f"{out_path}/{band}/{file.split('.')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif"):
                            
                            aff = src.transform
                            window = window_from_extent(xmin, xmax, ymin, ymax, aff)
                            width, height = src.width, src.height
                            arr = src.read(window=window)
                            
                            os.makedirs(f"{out_path}/{band}", exist_ok=True)
                            
                            if np.any(arr) == True or band == "cloud_mask_reprojected_uint16":
                                #print(band, src.crs)  
                            
                                if arr.shape[1] >= 128 and arr.shape[2] >= 128:
                                    pass
                                else:
                                    continue

                                #print(arr.shape)
                                out_meta.update(height = arr.shape[1],
                                            width = arr.shape[2],
                                            transform = src.window_transform(window), #src.window_transform(window)
                                            driver = 'GTiff'
                                            )
                                #print(f"Wrote file: {out_path}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE']}_{xmin}_{xmax}_{ymin}_{ymax}.tif")
                                with rasterio.open(f"{out_path}/{band}/{file.split('.')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif", "w", **out_meta) as dest:
                                    dest.write(arr)
                                
                                break
       
       
def cut_raster_to_date_v2(in_dir, out_path, shape, band):
    
    for file in sorted(os.listdir(os.path.join(in_dir, band))):

        if file.endswith(".tif"):

            if band == "cloud_mask_reprojected_uint16":
                date = datetime.datetime.strptime(file.split('_')[2], "%Y-%m-%d").date()
            else:
                date = datetime.datetime.strptime(file.split('_')[1], "%Y-%m-%d").date()

            lower_date = date - datetime.timedelta(days=45)
            upper_date = date + datetime.timedelta(days=45)
            for index, row in tqdm.tqdm(shape.iterrows(), total=len(shape.index)):
                if row.geometry is None:
                        continue
        
                if datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date() >= lower_date and datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date() <= upper_date:
                    
                    with rasterio.open(f"{in_dir}/{band}/{file}", ) as src:
                        out_meta = src.meta.copy()
                        width, height = src.width, src.height
                        
                        xmin, ymin, xmax, ymax = row.geometry.bounds
                        if not os.path.exists(f"{out_path}/{band}/{file.split('.')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif"):
                            
                            aff = src.transform
                            window = window_from_extent(xmin, xmax, ymin, ymax, aff)
                            width, height = src.width, src.height
                            arr = src.read(window=window)
                            
                            os.makedirs(f"{out_path}/{band}", exist_ok=True)
                            
                            if np.any(arr) == True or band == "cloud_mask_reprojected_uint16":
                                #print(band, src.crs)  
                            
                                if arr.shape[1] >= 128 and arr.shape[2] >= 128:
                                    pass
                                else:
                                    continue

                                #print(arr.shape)
                                out_meta.update(height = arr.shape[1],
                                            width = arr.shape[2],
                                            transform = src.window_transform(window), #src.window_transform(window)
                                            driver = 'GTiff'
                                            )
                                #print(f"Wrote file: {out_path}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE']}_{xmin}_{xmax}_{ymin}_{ymax}.tif")
                                with rasterio.open(f"{out_path}/{band}/{file.split('.')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif", "w", **out_meta) as dest:
                                    dest.write(arr)                         

def cut_density_raster_to_date(file, out_path, shape):
    for index, row in tqdm.tqdm(shape.iterrows(), total=len(shape.index)):
        with rasterio.open(file) as src:
            out_meta = src.meta.copy()
            if row.geometry is None:
                continue
            xmin, ymin, xmax, ymax = row.geometry.bounds
            if not os.path.exists(f"{out_path}/{os.path.basename(file).split('_')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif"):

                aff = src.transform
                window = window_from_extent(xmin, xmax, ymin, ymax, aff)
                arr = src.read(window=window)
                
                os.makedirs(f"{out_path}", exist_ok=True)
                
                if np.any(arr) == True:
                
                    if arr.shape[1] >= 128 and arr.shape[2] >= 128:
                        pass
                    else:
                        continue

                    out_meta.update(height = arr.shape[1],
                                    width = arr.shape[2],
                                    transform = src.window_transform(window), #src.window_transform(window)
                                    driver = 'GTiff',
                                    nodata = 0,
                                    )
                    
                    #print(f"Wrote file: {out_path}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE']}_{xmin}_{xmax}_{ymin}_{ymax}.tif")
                    with rasterio.open(f"{out_path}/{os.path.basename(file).split('_')[0]}_._{row['IMAGENAME'].split('.')[0]}_{datetime.datetime.strptime(row['ACQDATE'], '%Y-%m-%dT%H:%M:%S.%fZ').date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif", "w", **out_meta) as dest:
                        dest.write(arr)
                else:
                    #print("Skipped blank windowed read.")
                    pass
                

def match_filenames(density_dir: str, raster_dir: str, bands: list, outfile: str, verbose: bool = False):
    density_fps = os.listdir(density_dir)
    density_path = [f"{density_dir}/{density_fp}" for density_fp in density_fps]

    raster_fps = [os.listdir(f"{raster_dir}/{band}") for band in bands]
    blue, green, red, nir, swir1, swir2, pan, cloud_mask = raster_fps

    blue_name = [blue_fp[25:-4] for blue_fp in blue]
    blue_path = [f"{raster_dir}/Blue/{blue_fp}" for blue_fp in blue]
    blue_dict = {blue_name[i]: blue_path[i] for i in range(len(blue))}

    green_name = [green_fp[26:-4] for green_fp in green]
    green_path = [f"{raster_dir}/Green/{green_fp}" for green_fp in green]
    green_dict = {green_name[i]: green_path[i] for i in range(len(green))}

    red_name = [red_fp[24:-4] for red_fp in red]
    red_path = [f"{raster_dir}/Red/{red_fp}" for red_fp in red]
    red_dict = {red_name[i]: red_path[i] for i in range(len(red))}

    nir_name = [nir_fp[24:-4] for nir_fp in nir]
    nir_path = [f"{raster_dir}/NIR/{nir_fp}" for nir_fp in nir]
    nir_dict = {nir_name[i]: nir_path[i] for i in range(len(nir))}

    swir1_name = [swir1_fp[26:-4] for swir1_fp in swir1]
    swir1_path = [f"{raster_dir}/SWIR1/{swir1_fp}" for swir1_fp in swir1]
    swir1_dict = {swir1_name[i]: swir1_path[i] for i in range(len(swir1))}

    swir2_name = [swir2_fp[26:-4] for swir2_fp in swir2]
    swir2_path = [f"{raster_dir}/SWIR2/{swir2_fp}" for swir2_fp in swir2]
    swir2_dict = {swir2_name[i]: swir2_path[i] for i in range(len(swir2))}

    pan_name = [pan_fp[24:-4] for pan_fp in pan]
    pan_path = [f"{raster_dir}/Pan/{pan_fp}" for pan_fp in pan]
    pan_dict = {pan_name[i]: pan_path[i] for i in range(len(pan))}

    cloud_mask_name = [cloud_mask_fp[31:-4] for cloud_mask_fp in cloud_mask]
    cloud_mask_path = [f"{raster_dir}/cloud_mask_reprojected_uint16/{cloud_mask_fp}" for cloud_mask_fp in cloud_mask]
    cloud_mask_dict = {cloud_mask_name[i]: cloud_mask_path[i] for i in range(len(cloud_mask))}
    
    final_array = []
    for density in tqdm.tqdm(density_path):
        density_name = density.split("/")[5][10:-4]
        
        training_raster = []
        
        blue_fn = blue_dict.get(density_name, None)
        if blue_fn is not None:
            training_raster.append(blue_fn)
        
        green_fn = green_dict.get(density_name, None)
        if green_fn is not None:
            training_raster.append(green_fn)

        red_fn = red_dict.get(density_name, None)
        if red_fn is not None:
            training_raster.append(red_fn)

        nir_fn = nir_dict.get(density_name, None)
        if nir_fn is not None:
            training_raster.append(nir_fn)

        swir1_fn = swir1_dict.get(density_name, None)
        if swir1_fn is not None:
            training_raster.append(swir1_fn)

        swir2_fn = swir2_dict.get(density_name, None)
        if swir2_fn is not None:
            training_raster.append(swir2_fn)

        pan_fn = pan_dict.get(density_name, None)
        if pan_fn is not None:
            training_raster.append(pan_fn)

        cloud_mask_fn = cloud_mask_dict.get(density_name, None)
        if cloud_mask_fn is not None:
            training_raster.append(cloud_mask_fn)

        training_raster.append(density)

        if len(training_raster) == 9:
            final_array.append(training_raster)
    
    with open(outfile, "wb") as f:
        pickle.dump(final_array, f)
        
    if verbose:
        print(f"{len(final_array)} training examples written to {outfile}")
    
    return final_array


def check_and_resize_images(config: object, data: list, out_path: str, outfile: str, verbose: bool = False):
    window_size = config.INPUT_IMAGE_HEIGHT, config.INPUT_IMAGE_WIDTH

    out_data = []

    for rasters in tqdm.tqdm(data):
        resized = []
        out_raster = os.path.basename(rasters[0])[5:]
        band = 1
        for raster in rasters:
            with rasterio.open(raster) as src:
                out_meta = src.meta.copy()
                # Calculate the center of the raster
                center_x, center_y = src.width // 2, src.height // 2

                # Define the window
                left = center_x - window_size[0] // 2
                top = center_y - window_size[1] // 2
                window = rasterio.windows.Window(left, top, *window_size)

                # Read the window from the raster
                window_data = src.read(1, window=window)
            
                if window_data.max() == 0:
                    #print("Zero raster")
                    break
                
                if window_data.dtype == np.float32 and window_data.max() < 1:
                    window_data = window_data * 10000
                    window_data = window_data.astype(np.uint16)
                
                else:
                    window_data = window_data.astype(np.uint16)
                    
                resized.append(window_data)
                band += 1
        
        if len(resized) == 9:
            raster_array = np.asarray(resized)
            
            out_data.append(raster_array)
            
            out_meta.update({"height": window_size[0],
                            "width": window_size[1],
                            "transform": rasterio.windows.transform(window, src.transform),
                            "count": raster_array.shape[0],
                            "dtype": raster_array.dtype})
            
            
            with rasterio.open(f"{out_path}/{out_raster}", "w", **out_meta) as dest:
                dest.write(raster_array)

    out_data = np.asarray(out_data)

    with open(outfile, "wb") as f:
        pickle.dump(out_data, f)
    
    if verbose:
        print(f"{len(out_data)} training examples written to {outfile}")
        
    return out_data