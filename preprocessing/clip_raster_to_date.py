import rasterio
import pandas as pd
import geopandas as gpd
import datetime
import os
import numpy as np
import matplotlib.pyplot as plt
import tqdm
import multiprocessing as mp
import warnings
warnings.filterwarnings('ignore')


def cut_raster_to_date(in_dir, out_path, shape, band):
    for index, row in tqdm.tqdm(shape.iterrows(), total=len(shape.index)):
        for file in sorted(os.listdir(os.path.join(in_dir, band))):

            if file.endswith(".tif"):

                if band == "cloud_mask_reprojected_uint16":
                    date = datetime.datetime.strptime(file.split('_')[2], "%Y-%m-%d").date()
                else:
                    date = datetime.datetime.strptime(file.split('_')[1], "%Y-%m-%d").date()

                lower_date = date - datetime.timedelta(days=45)
                upper_date = date + datetime.timedelta(days=45)
                
                #if row['area'] <= 50000000:
                #    pass
                
                if row["ACQDATE"] >= lower_date and row["ACQDATE"] <= upper_date:
                    
                    with rasterio.open(f"{in_dir}/{band}/{file}") as src:
                        out_meta = src.meta.copy()
                        #print(row.geometry.bounds)
                        xmin, ymin, xmax, ymax = row.geometry.bounds
                        if not os.path.exists(f"{out_path}/{band}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE'].date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif"):
                            #print(xmin, ymin, xmax, ymax)
                            
                            aff = src.transform
                            window = window_from_extent(xmin, xmax, ymin, ymax, aff)
                            arr = src.read(window=window)
                            
                            os.makedirs(f"{out_path}/{band}", exist_ok=True)
                            
                            if np.any(arr) == True or band == "cloud_mask_reprojected_uint16":
                                #print(band, src.crs)  
                                if arr.shape[1] >= 128 and arr.shape[2] >= 128 and band!="Pan":
                                    pass
                                elif arr.shape[1] >= 256 and arr.shape[2] >= 256 and band=="Pan":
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
                                with rasterio.open(f"{out_path}/{band}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE'].date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif", "w", **out_meta) as dest:
                                    dest.write(arr)
                                    

    def cut_density_raster_to_date(in_dir, out_path, shape):
        for index, row in tqdm.tqdm(shape.iterrows(), total=len(shape.index)):
            
            if row['area'] <= 50000000:
                pass
            
            else:        
                for file in sorted(os.listdir(in_dir)):
                    if file.endswith(".tif"):
                        with rasterio.open(f"{in_dir}/{file}") as src:
                            out_meta = src.meta.copy()
                            #print(row.geometry.bounds)
                            xmin, ymin, xmax, ymax = row.geometry.bounds
                            #print(xmin, ymin, xmax, ymax)
                            
                            aff = src.transform
                            window = window_from_extent(xmin, xmax, ymin, ymax, aff)
                            arr = src.read(window=window)
                            
                            os.makedirs(f"{out_path}", exist_ok=True)
                            
                            if np.any(arr) == True:
                                #lt.imshow(arr[0])
                                #plt.show()
                                out_meta.update(height = arr.shape[1],
                                            width = arr.shape[2],
                                            transform = src.window_transform(window), #src.window_transform(window)
                                            driver = 'GTiff',
                                            nodata = 0,
                                            )
                                #print(f"Wrote file: {out_path}/{file.split('.')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE']}_{xmin}_{xmax}_{ymin}_{ymax}.tif")
                                with rasterio.open(f"{out_path}/{file.split('_')[0]}_._{row['TILENAME'].split('.')[0]}_{row['ACQDATE'].date()}_{xmin}_{xmax}_{ymin}_{ymax}.tif", "w", **out_meta) as dest:
                                    dest.write(arr)
                            else:
                                #print("Skipped blank windowed read.")
                                pass
        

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


if __name__ == '__main__':
    early = gpd.read_file("/mnt/sdd/NASA_SEN/Senegal/Senegal_2017_2023_PV_mosaic/early_cutlines_with_tile_info.gpkg")
    late = gpd.read_file("/mnt/sdd/NASA_SEN/Senegal/Senegal_2017_2023_PV_mosaic/late_cutlines_with_tile_info.gpkg")

    rdf = gpd.GeoDataFrame( pd.concat([early, late], ignore_index=True))
    rdf = rdf.to_crs('epsg:3395')
    rdf.crs
    rdf["area"] = rdf.area
    rdf
    rdf = rdf.to_crs('epsg:4326')

    merged_dir = "/mnt/sdc/landsat_senegal_data/merged"
    density_dir = '/mnt/sdc/landsat_senegal_data/density'
    density_path = "/mnt/sdc/landsat_senegal_data/density_cut"
    merged_path = "/mnt/sdc/landsat_senegal_data/merged_cut"
    bands = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "Pan", "cloud_mask_reprojected_uint16"]
    multiprocess = False


    if multiprocess:
        mergers = []
        for band in bands:
            merger_p = mp.Process(target=cut_raster_to_date, args=(merged_dir, merged_path, rdf, band))
            merger_p.daemon = True
            merger_p.start()
            mergers.append(merger_p)
        print("Readers started")

        print("Waiting for all processes to end...")

        [merger_p.join() for merger_p in mergers]

    #for band in bands:
    cut_raster_to_date(merged_dir, merged_path, rdf, "Pan")