import rasterio
from rasterio.windows import Window
from rasterio.merge import merge
import glob
import os
import numpy as np
import matplotlib.pyplot as plt
import tqdm


def gap_fill(landsat_dir, gapfill_dir, out_dir):
    gf_dirs = os.listdir(gapfill_dir)
    for gf_dir in tqdm.tqdm(gf_dirs):
        if gf_dir == "shapefiles":
            continue
        gf_rasters = sorted(glob.glob(os.path.join(gapfill_dir, gf_dir, "**/*_image.tif"), recursive=True))
        for gf_raster in gf_rasters:
            gf_raster_split = gf_raster.split("/")
            ls_raster = os.path.join(landsat_dir, gf_raster_split[-3], gf_raster_split[-2], gf_raster_split[-1])
            out_path = os.path.join(out_dir, gf_raster_split[-3], gf_raster_split[-2])
            os.makedirs(out_path, exist_ok=True)
            out_path = os.path.join(out_path, gf_raster_split[-1])
            if os.path.exists(out_path):
                print(f"Skipping {out_path}")
                continue
            with rasterio.open(ls_raster) as ls:
                meta = ls.meta.copy()
                
                with rasterio.open(gf_raster) as gf:
                    out_rst, out_transform = merge([ls, gf], bounds=ls.bounds, res=ls.res)
                    
                    with rasterio.open(out_path, 'w', **meta) as out:
                        out.write(out_rst)


if __name__ == "__main__":
    landsat_dir = "/mnt/sdd/Sahel_Landsat89"
    gapfill_dir = "/mnt/sdc/Sahel_Landsat_l89_redo_mean"
    out_dir = "/mnt/sdc/Sahel_Landsat_89_gapfilled"
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(out_dir):
        gf_dirs = os.listdir(gapfill_dir)
        gap_fill(landsat_dir, gapfill_dir, out_dir)
    
    