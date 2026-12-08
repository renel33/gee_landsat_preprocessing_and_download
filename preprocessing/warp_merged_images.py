import rasterio
import os
from osgeo import gdal 


def reproject(input_dir, dst_file, dst_srs):
    """Reproject images to a different SRS.

    Args:
        input_dir (str): Path to directory with input images.
        dst_file (str): Path to directory where reprojected images will be saved.
        dst_srs (str): Destination SRS.
    """
    for file in os.listdir(input_dir):
        if file.endswith(".tif"):
            print(file)
            
            src_path = os.path.join(input_dir, file)
            dst_path = os.path.join(dst_file, file)

            with rasterio.open(src_path) as src:
                src_srs = src.crs

            # Warp image
            gdal.Warp(dst_path, src_path, format='GTiff', outputType=gdal.GDT_UInt16, srcSRS=src_srs, dstSRS=dst_srs)


def float2int(input_dir, dst_file):
    """Convert float images to uint16.

    Args:
        input_dir (str): Path to directory with input images.
        dst_file (str): Path to directory where converted images will be saved.
    """
    for file in os.listdir(input_dir):
        if file.endswith(".tif"):
            
            
            src_path = os.path.join(input_dir, file)
            dst_path = os.path.join(dst_file, file)

            with rasterio.open(src_path) as src:
                src_data = src.read()
                src_meta = src.meta.copy()

            print(f"Read file: {file}")

            # Convert float to uint16
            src_data = src_data.astype('uint16')
            src_meta.update(dtype=rasterio.uint16,
                            nodata=9999)

            # Write converted image
            with rasterio.open(dst_path, 'w', **src_meta) as dst:
                dst.write(src_data)

            print(f"Converted file: {file}")


def float2int(input_dir, dst_file):
    """Convert float images to uint16.

    Args:
        input_dir (str): Path to directory with input images.
        dst_file (str): Path to directory where converted images will be saved.
    """
    for file in os.listdir(input_dir):
        if file.endswith(".tif"):
            
            
            src_path = os.path.join(input_dir, file)
            dst_path = os.path.join(dst_file, file)

            with rasterio.open(src_path) as src:
                src_data = src.read()
                src_meta = src.meta.copy()

            print(f"Read file: {file}")

            # Convert float to uint16
            src_data = src_data.astype('uint16')
            src_meta.update(dtype=rasterio.uint16,
                            nodata=9999)

            # Write converted image
            with rasterio.open(dst_path, 'w', **src_meta) as dst:
                dst.write(src_data)

            print(f"Converted file: {file}")


def resample(input_dir, dst_file, dst_res):
    """Resample images to a different resolution.

    Args:
        input_dir (str): Path to directory with input images.
        dst_file (str): Path to directory where resampled images will be saved.
        dst_res (int): Destination resolution.
    """
    for file in os.listdir(input_dir):
        if file.endswith(".tif"):
            print(file)
            
            src_path = os.path.join(input_dir, file)
            dst_path = os.path.join(dst_file, file)

            if not os.path.exists(dst_path):

                # Resample image
                gdal.Warp(dst_path, src_path, format='GTiff', outputType=gdal.GDT_UInt16, xRes=dst_res, yRes=dst_res)

if __name__ == "__main__":
    bands = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2"]
    for band in bands:
        # Define source and destination file paths
        input_dir = f"/mnt/sdc/landsat_senegal_data/merged/{band}"
        dst_file = f"/mnt/sdc/landsat_senegal_data/merged/{band}_15"
        os.makedirs(dst_file, exist_ok=True)

        # Define source and destination SRS
        dst_srs = "EPSG:4326"
        dst_res = 15
        #reproject(input_dir, dst_file, dst_srs)
        #float2int(input_dir, dst_file)

        resample(input_dir, dst_file, dst_res)

