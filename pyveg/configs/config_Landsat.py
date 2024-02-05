from pyveg.coordinates import coordinate_store
from pyveg.configs.collections import data_collections
import pandas as pd
import os

master = pd.read_csv("/home/rscph/rene/monitoring-ecosystem-resilience/pyveg/configs/senegal_points_gee.csv")

file_path = os.path.realpath(__file__)
base = os.path.basename(file_path)
global_id = int(base.split("_")[2])

name = f"Process{global_id}Coordinate"

# Define location to save all outputs
output_location = f"/nfs/Users/Rene/sen_data/coords_{global_id}_Landsat"
output_location_type = "local"

# modify this line to set coords based on entries in `coordinates.py`
coordinate_id = global_id

# parse selection. Note (long, lat) GEE convention.
entry = master.loc[coordinate_id]
coordinates = (entry.longitude, entry.latitude)

date_range = ["1999-05-01", "2023-10-01"]

# From the dictionary entries in data_collections.py, which shall we use
# (these will become "Sequences")
collections_to_use = ["Landsat7"]

# Dictionary defining what Modules should run in each Sequence.

modules_to_use = {"Landsat7": ["VegetationDownloaderL7"]}
