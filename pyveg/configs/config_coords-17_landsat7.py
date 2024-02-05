from pyveg.coordinates import coordinate_store
from pyveg.configs.collections import data_collections
import pandas as pd
import os
import datetime

# modify this line to set coords based on entries in `coordinates.py`
global_id = 119

master = pd.read_csv("/home/rene1337/RSCPH/monitoring-ecosystem-resilience/pyveg/configs/senegal_points_gee_015deg.csv")

name = f"Process{global_id}Coordinate"

# Define location to save all outputs
output_location = f"/home/rene1337/RSCPH/monitoring-ecosystem-resilience/coord_{global_id}_{datetime.datetime.now()}"

output_location_type = "local"

coordinate_id = global_id

# parse selection. Note (long, lat) GEE convention.
entry = master.loc[coordinate_id]
coordinates = (entry.longitude, entry.latitude)


date_range = ["2009-02-01", "2009-12-01"]

# From the dictionary entries in data_collections.py, which shall we use
# (these will become "Sequences")
collections_to_use = ["Landsat7"]

# Dictionary defining what Modules should run in each Sequence.

modules_to_use = {"Landsat7": ["VegetationDownloaderL7"]}