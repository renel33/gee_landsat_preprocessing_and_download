from pyveg.src.subgraph_centrality import *
import pandas as pd
import time
import rasterio
import numpy as np
import os
from skimage.filters import threshold_otsu
import glob
import tqdm
import pickle
import datetime
import matplotlib.pyplot as plt
import multiprocessing as mp
import json
import geopandas as gpd
import warnings
warnings.filterwarnings("ignore")


def create_overlapping_views(image, view_shape=(100, 100), overlap=0.50):
    stride = int(view_shape[0] * (1 - overlap))
    shape = ((image.shape[0] - view_shape[0]) // stride + 1, (image.shape[1] - view_shape[1]) // stride + 1) + view_shape
    strides = (stride * image.strides[0], stride * image.strides[1]) + image.strides
    views = np.lib.stride_tricks.as_strided(image, shape=shape, strides=strides)
    return views


def flatten_views(views):
    return views.reshape(-1, views.shape[2], views.shape[3])


def reverse_binary(binary_image, max_value=255):
	return np.where(binary_image == 0, max_value, 0)
 
 
def reconstruct_from_views(views, view_shape=(100, 100), overlap=0.50):
    stride = int(view_shape[0] * (1 - overlap))
    reconstructed_shape = (
        (views.shape[0] - 1) * stride + view_shape[0],
        (views.shape[1] - 1) * stride + view_shape[1]
    )

    reconstructed_image = np.zeros(reconstructed_shape, dtype=views.dtype)

    for i in range(views.shape[0]):
        for j in range(views.shape[1]):
            y_start = i * stride
            x_start = j * stride
            reconstructed_image[y_start:y_start + view_shape[0], x_start:x_start + view_shape[1]] = np.median(
                np.stack([
                    reconstructed_image[y_start:y_start + view_shape[0], x_start:x_start + view_shape[1]],
                    views[i, j]
                ], axis=0),
                axis=0
            )

    return reconstructed_image


def save_json(out_dict, output_dir, output_filename, verbose=False):
    """
    Given a dictionary, save
    to requested filename -
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, output_filename)

    with open(output_path, "w") as fp:
        json.dump(out_dict, fp, indent=2)
    if verbose:
        print("Saved json file '{}'".format(output_path))


def process_sub_image(arguments):
    i, ndvi, output_location, date_string, coordinates = arguments
    # run network centrality
    thresh = threshold_otsu(ndvi)
    binary = ndvi > thresh
    binary = reverse_binary(binary, max_value=1)
    
    feature_vec, _ = subgraph_centrality(binary, threshold=binary.max())
    
    nc_result = feature_vector_metrics(feature_vec)
    nc_result["sub_image_id"] = i
    nc_result["feature_vec"] = list(feature_vec)
    nc_result["average_ndvi"] = np.mean(ndvi)
    nc_result["date"] = date_string
    nc_result["coordinates"] = coordinates
    
    # save individual result for sub-image to tmp json, will combine later.
    save_json(
        nc_result, output_location, f"network_centrality_sub{i}.json", verbose=False
    )


def subgraph_centrality_calculation(views, date_string, output_location, coordinate):
    with mp.Pool(processes=10) as pool:
        with tqdm.tqdm(total=len(views), desc=f"Computing subgraph centrality for date: {date_string}") as pbar:
            # prepare the arguments for the process_sub_image function
            arguments = [
                (   i,
                    view,
                    output_location,
                    date_string,
                    coordinate,
                )
                for i, view in enumerate(views)
            ]
            for view in pool.imap_unordered(process_sub_image, arguments):
            #pool.starmap(process_sub_image, arguments)
                pbar.update()
                

def consolidate_json_to_list(json_dir, output_dir=None, output_filename=None):
    """
    Load all the json files (e.g. from individual sub-images), and return
    a list of dictionaries, to be written out into one json file.

    Parameters
    ==========
    json_dir: str, full path to directory containing temporary json files
    output_dir: str, full path to desired output directory.
                     Can be None, in which case no output written to disk.
    output_filename: str, name of the output json file.
                     Can be None, in which case no output written to disk.

    Returns
    =======
    results: list of dicts.
    """
    results = []

    # if input dir doesn't exist, return
    if not os.path.exists(json_dir):
        print("No sub-images processed!")
        return results

    for filename in os.listdir(json_dir):
        results.append(json.load(open(os.path.join(json_dir, filename))))
    if output_dir and output_filename:
        save_json(results, output_dir, output_filename)
    return results


def main(ids, coordinates):
    for id, coordinate in tqdm.tqdm(zip(ids, coordinates), total=len(ids), desc="Processing tiles"):
        try:
            input_tile = "/mnt/sdc/landsat_senegal_data/coord_files/coords_{}_Landsat/gee_Landsat/".format(id)
            for file in tqdm.tqdm(sorted(os.listdir(input_tile)), desc = f"Processing dates for tile: {id}"):
                try:
                    date_dir = os.path.join(input_tile, file)
                    
                    if os.path.exists(os.path.join(date_dir, "NC", f"network_centrality_{id}_{file}.json")):
                        print("Already processed: ", file)
                        continue
                    rasters = glob.glob(date_dir + "/RAW" + "/*.tif")
                    red = [f for f in rasters if "Red" in f]
                    nir = [f for f in rasters if "NIR" in f]
                    
                    if len(red) == 0 or len(nir) == 0:
                        continue
                    
                    red = red[0]
                    nir = nir[0]
                    
                    with rasterio.open(red) as src:
                        red = src.read(1)
                    with rasterio.open(nir) as src:   
                        nir = src.read(1)
                        
                    ndvi = (nir.astype(float) - red.astype(float)) / (nir.astype(float) + red.astype(float))
                    ndvi = np.nan_to_num(ndvi)
                    
                    views = create_overlapping_views(ndvi, view_shape=(50, 50), overlap=0.0)
                    flattened_views = flatten_views(views)
                    
                    subgraph_centrality_calculation(flattened_views, file, date_dir + "/NC_sub", coordinate)

                    consolidate_json_to_list(date_dir + "/NC_sub", date_dir + "/NC", f"network_centrality_{id}_{file}.json")
                    
                except Exception as e:
                    print(f"An error occurred while processing file {file}: {e}")
                    with open(os.path.join(input_tile, "error.txt"), "a") as f:
                        f.write(f"\n {str(e)}")
                        
        except Exception as e:
            print(f"An error occurred while processing file {id}: {e}") 
            with open(os.path.join(input_tile, "error.txt"), "a") as f:
                    f.write(f"\n {str(e)}")
                    
                    
if __name__ == "__main__":
    shape = gpd.read_file("/home/rene1337/RSCPH/gee_landsat_preprocessing_and_download/pyveg/configs/sen_01deg_id_subsample.shp")
    shape["lon"] = shape.centroid.x
    shape["lat"] = shape.centroid.y
    shape["coordinates"] = shape[["lon", "lat"]].values.tolist()
    ids = shape["id"].tolist()
    coordinates = shape["coordinates"].tolist()

    main(ids, coordinates)