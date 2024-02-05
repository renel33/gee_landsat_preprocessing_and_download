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
import multiprocessing as mp
from multiprocessing import Pool

# download imagery
def download_vegetation_in_parallel(coords, id, config, date_range, output_dir):
    vd = LandsatDownloader("Landsat")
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


if __name__ == "__main__":
    master = pd.read_csv("/home/rene1337/RSCPH/gee_landsat_preprocessing_and_download/pyveg/configs/senegal_points_gee_010deg.csv")
    points_list = [[row["longitude"], row["latitude"]] for index, row in master.iterrows()]
    ids = master.index.to_list()
    print(len(ids))
    name = "ProcessAllCoordinates"
    num_processes = 39
    multiprocess = True
    config = data_collections["Landsat"]
    sar_config = data_collections["Palsar"]
    date_range = ["2006-12-01","2023-11-01"]

    output_dir = "/mnt/sdc/landsat_senegal_data/coord_files"
    
    if not os.path.exists(output_dir):
        os.mkdir(output_dir)

    if multiprocess:
        pool = Pool(num_processes)
        pbar = tqdm.tqdm(total=len(points_list), desc="Downloading imagery from GEE")
        
        def update(*a):
            pbar.update()
        
        results = []
        for i in range(pbar.total):
            
            result = pool.apply_async(download_sar_in_parallel, args=(points_list[i], ids[i], sar_config, date_range, output_dir,), callback=update)
            results.append(result)

        pool.close()
        pool.join()

        vds = [result.get() for result in results]
   
    #download_vegetation_in_parallel(points_list[0], ids[0], config, date_range, output_dir)
    download_sar_in_parallel(points_list[0], ids[0], sar_config, date_range, output_dir)