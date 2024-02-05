import rasterio
import numpy as np
import os
import pickle
import tqdm
import shutil


if __name__ == "__main__":
    raster_dir = "/mnt/sdc/landsat_senegal_data/merged_cut_new_v4"
    density_dir = "/mnt/sdc/landsat_senegal_data/15m_density_clipped_v4"
    outfile = "/mnt/sdc/landsat_senegal_data/density_training_v1.pkl"
    bands = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "Pan", "cloud_mask_reprojected_uint16"]
    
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
    
    process = True
    
    '''print(len(density_path))
    print(len(blue_dict))
    print(len(green_dict))
    print(len(red_dict))
    print(len(nir_dict))
    print(len(swir1_dict))
    print(len(swir2_dict))
    print(len(pan_dict))
    print(len(cloud_mask_dict))'''
    
    print(density_path[0].split("/")[5][10:-4])
    print(blue_name[0])
    print(blue_dict.get(density_path[0].split("/")[5][10:-4], None))
    
    
    if process:
        final_array = []
        for density in tqdm.tqdm(density_path):
            density_name = density.split("/")[5][10:-4]
            #print(density_name)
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

            if len(training_raster) > 1:
                print(len(training_raster))
            
            if len(training_raster) == 9:
                final_array.append(training_raster)
            
        print(len(final_array))
        
        with open(outfile, "wb") as f:
            pickle.dump(final_array, f)
