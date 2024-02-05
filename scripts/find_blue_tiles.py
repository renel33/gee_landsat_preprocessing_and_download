import os
import tqdm


input_dir = "/mnt/sdc/landsat_senegal_data/"
paths = []
for coord in tqdm.tqdm(sorted(os.listdir(input_dir))):
    if coord != "merged" and coord != "merged_cut" and coord != "density" and coord != "density_cut":
        #print(coord)
        coord_path = os.path.join(input_dir, coord, "gee_Landsat")
        for date in os.listdir(coord_path):
            date_path = os.path.join(coord_path, date, "RAW")
            #print(os.listdir(date_path))
            if not "download.Blue.tif" in os.listdir(date_path) and len(os.listdir(date_path)) > 0:
                print("No blue")
                print(date_path)
                paths.append(date_path)

    #print(len(paths))
            
                