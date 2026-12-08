import os
import geopandas as gpd
import rasterio
import glob

drought_aoi = gpd.read_file("/home/rene1337/RSCPH/gee_landsat_preprocessing_and_download/pyveg/configs/sen_01deg.shp")
#africa = gpd.read_file("/home/rene1337/RSCPH/dryland_connectivity_and_resilience/shapefiles/africa/africa-outline-with-countries_6.geojson")
#countries = africa[["admin", "geometry"]]
print(len(drought_aoi.index))
#drought_aoi = drought_aoi.sjoin(countries)
drought_aoi["region_siz"] = 0.10
drought_aoi["centroid"] = drought_aoi["geometry"].centroid
drought_aoi["latitude"] = drought_aoi["centroid"].y
drought_aoi["longitude"] = drought_aoi["centroid"].x
drought_aoi.drop(columns=["id","left","top","right","bottom"], inplace=True)
drought_aoi.reset_index(inplace=True, drop=True)
drought_aoi.to_csv("/home/rene1337/RSCPH/gee_landsat_preprocessing_and_download/pyveg/configs/senegal_points_gee_010deg.csv", index=False)
print(drought_aoi)