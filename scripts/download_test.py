import ee
import google
credentials, project_id = google.auth.default()
ee.Initialize(credentials, project='renearumlee')

import pandas as pd
import numpy as np
import folium
from folium import plugins
import geemap
from google.api_core import retry
import io

from google.api_core import retry
from IPython.display import Image
from matplotlib import pyplot as plt
from numpy.lib import recfunctions as rfn

import concurrent
import ee
import google
import io
import multiprocessing
import numpy as np
import requests
from shapely.geometry import Polygon
import geemap

coefficients = {
  "itcps": ee.Image.constant([0.0003, 0.0088, 0.0061, 0.0412, 0.0254, 0.0172]).multiply(10000),
  "slopes": ee.Image.constant([0.8474, 0.8483, 0.9047, 0.8462, 0.8937, 0.9071])
}

def etm2oli(img):
  orig = img
  img = img.select(['Blue', 'Green', 'Red', 'NIR', 'SWIR1', 'SWIR2'])
  img = img.multiply(coefficients.get("slopes"))
  img = img.add(coefficients.get("itcps"))
  img = img.toUint16()
  img = img.addBands(orig.select([ 'Pan', 'QA_PIXEL', 'cloudMask']))
  return img

def rename_oli(img):
  return (img.select(
      ee.List(['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'B8', 'QA_PIXEL']),
      ee.List(['Blue', 'Green', 'Red', 'NIR','SWIR1', 'SWIR2', 'Pan','QA_PIXEL'])))


# Define a function to get and rename bands of interest from ETM+.
def rename_etm(img):
  return (img.select(
      ee.List(['SR_B1', 'SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B7','B8', 'QA_PIXEL']),
      ee.List(['Blue', 'Green', 'Red', 'NIR', 'SWIR1', 'SWIR2','Pan', 'QA_PIXEL'])))

def applyScaleFactors(image):
  opticalBands = image.select('SR_B.').multiply(0.0000275).add(-0.2)
  return image.addBands(opticalBands)

def cfmask(image):
    qa = image.select('QA_PIXEL')
    cloudsBitMask = 1 << 3
    cloudShadowBitMask = 1 << 4
    mask = qa.bitwiseAnd(cloudShadowBitMask).eq(0).And(qa.bitwiseAnd(cloudsBitMask).eq(0))
    image = image.updateMask(mask)
    invalid_mask = image.mask()
    invalid_pixels = invalid_mask
    image = image.addBands(invalid_pixels.select(["Pan"]).rename('cloudMask'))
    return image


# Define a function to prepare OLI images.
def prep_oli(img):
  orig = img
  img = applyScaleFactors(img)

  img = rename_oli(img)
  img = cfmask(img)
  #img = img.toShort()
  img = img.set({"sensor": "L8"})
  img = img.copyProperties(orig, orig.propertyNames())
  return img


# Define a function to prepare TM/ETM+ images.
def prep_etm(img):
  orig = img
  img = applyScaleFactors(img)
  img = rename_etm(img)
  img = cfmask(img)
  img = etm2oli(img)
  #img = img.toShort()
  img = img.set({"sensor": "L7"})
  img = img.copyProperties(orig, orig.propertyNames())
  return img


if __name__ == "__main__":
    bounds = [
            [
              -13.947469175083569,
              14.800014374495802
            ],
            [
              -13.947469175083569,
              14.767445915256175
            ],
            [
              -13.915638245943796,
              14.767445915256175
            ],
            [
              -13.915638245943796,
              14.800014374495802
            ],
            [
              -13.947469175083569,
              14.800014374495802
            ]
          ]
    aoi = ee.Geometry.Polygon(bounds)
    aoi_geojson = aoi.getInfo()
    start_date = '2016-10-01'
    end_date = '2016-12-01'

    #start_date, end_date = '2007-05-01', '2007-10-01'
    etm_sr = ee.ImageCollection("LANDSAT/LE07/C02/T1_L2").filterBounds(aoi).filterDate(start_date, end_date)
    etm_pan = ee.ImageCollection("LANDSAT/LE07/C02/T1_TOA").select(["B8"]).filterBounds(aoi).filterDate(start_date, end_date)
    oli_sr = ee.ImageCollection("LANDSAT/LC08/C02/T1_L2").filterBounds(aoi).filterDate(start_date, end_date)
    oli_pan = ee.ImageCollection("LANDSAT/LC08/C02/T1_TOA").select(["B8"]).filterBounds(aoi).filterDate(start_date, end_date)
    oli9_sr = ee.ImageCollection("LANDSAT/LC09/C02/T1_L2").filterBounds(aoi).filterDate(start_date, end_date)
    oli9_pan = ee.ImageCollection("LANDSAT/LC09/C02/T1_TOA").select(["B8"]).filterBounds(aoi).filterDate(start_date, end_date)
    etm_col = etm_sr.combine(etm_pan)
    etm_col = etm_col.map(prep_etm)
    oli_col = oli_sr.combine(oli_pan)
    oli_col = oli_col.map(prep_oli)
    oli9_col = oli9_sr.combine(oli9_pan)
    oli9_col = oli9_col.map(prep_oli)
    col = etm_col.merge(oli_col).merge(oli9_col)

    ''' print(col.size().getInfo())
        info = col.getInfo()['features']
        for feature in info:
            for band in feature['bands']:
                print(band)
            for i in feature["properties"]["sensor"]:
                print(i)
'''

    image = col.median()
        
    # select only RGB + NDVI bands to download
    bands_to_select = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2", "Pan", "cloudMask"]
    images = [image.select([band]) for band in bands_to_select]
    image = image.select(bands_to_select)
    image_list = [image]

    url_list = []
    for image in image_list:
        # get a URL from which we can download the resulting data
        try:
            url = image.getDownloadURL({
                                'region': aoi_geojson,
                                'scale': 15,
                                'filePerBand': True
                            })
            print(f"Got URL: {url}.")
            url_list.append(url)
            print("Retrieved URL")
        except Exception as e:
            print("Unable to get URL: {}".format(e))