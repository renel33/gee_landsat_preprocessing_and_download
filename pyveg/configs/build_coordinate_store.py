import pandas as pd
import numpy as np
from pyveg.coordinates import coordinate_store

points = pd.read_csv("/home/rene1337/RSCPH/pyveg/monitoring-ecosystem-resilience/points_2.csv")
points.drop(columns=["Unnamed: 0", "id", "points", "trend"], inplace = True)
new_points_index = points.index
new_start_index = len(coordinate_store.index)
new_index = np.arange(new_start_index, new_start_index + len(new_points_index), 1)
points = points.set_index(new_index)
master = pd.concat([coordinate_store, points])
#master.to_csv("/home/rene1337/RSCPH/monitoring-ecosystem-resilience/pyveg/configs/coordinates.csv")
print(len(master.index))