# GEE Landsat Preprocessing and Download

Scripts for downloading and preprocessing Landsat 7/8/9 time-series imagery from Google Earth Engine (GEE) for tree cover analysis across the Sahel region. This repository is the preprocessing companion to:

> **[Paper title]** — [Authors], *Nature Sustainability*, [Year]. DOI: [paper DOI]

The downstream analysis code is available at: https://github.com/<your-username>/landsat_tree_analysis

---

## Overview

The pipeline:
1. Defines a 0.1° grid covering the Sahel region (~4,000 tiles).
2. Downloads cloud-masked, gap-filled Landsat composites for each tile (2000–2020).
3. Computes seasonal phenological metrics (NDVI nadir, amplitude, timing).
4. Prepares image stacks for input to the tree cover detection model.

---

## Repository structure

```
gee_landsat_preprocessing_and_download/
├── pyveg/                          # Core library (GEE interface, download, processing)
│   ├── src/
│   │   ├── gee_interface.py        # GEE authentication and task management
│   │   ├── download_modules.py     # Tile download logic
│   │   ├── pyveg_pipeline.py       # Pipeline orchestration
│   │   ├── image_utils.py          # Image processing utilities
│   │   └── subgraph_centrality.py  # Vegetation connectivity metric
│   ├── configs/                    # Collection and coordinate configs
│   └── scripts/                    # Entry-point scripts
├── scripts/
│   ├── process_images.py           # Mosaic and process downloaded tiles
│   ├── gapfill_imagery.py          # Gap-fill cloudy pixels
│   ├── subgraph_centrality.py      # Compute connectivity metrics
│   └── preprocess_grid.py          # Build the 0.1° analysis grid
├── download_pheno_grid.py          # Download phenological time series (main entry point)
├── download_pheno_grid_v2.py       # Updated version with gap-filling
├── notebooks/                      # Exploratory notebooks
├── requirements.txt
├── LICENSE
└── README.md
```

---

## System requirements

- **OS**: Linux (tested on Ubuntu 20.04 and 22.04)
- **Python**: 3.8 – 3.11
- **GEE access**: A Google Earth Engine account is required (free for research; register at https://earthengine.google.com)
- **RAM**: ≥16 GB recommended
- **Network**: Downloads are submitted as GEE export tasks; outputs land in Google Drive

Key dependencies:

| Package | Version tested | Purpose |
|---|---|---|
| `earthengine-api` | 0.1.370 | GEE task submission |
| `geemap` | 0.29 | GEE helper utilities |
| `rasterio` | 1.3 | Raster I/O |
| `geopandas` | 0.13 | Grid and vector handling |
| `numpy` / `scipy` | 1.24 / 1.10 | Array operations |
| `GDAL` | 3.6 | Raster warp and mosaic |

---

## Installation

```bash
git clone https://github.com/renel33/gee_landsat_preprocessing_and_download.git
cd gee_landsat_preprocessing_and_download
pip install -r requirements.txt
```

Typical install time: ~10 minutes (conda recommended for GDAL).

Using conda:
```bash
conda create -n fmnr_gee python=3.10
conda activate fmnr_gee
conda install -c conda-forge gdal rasterio geopandas
pip install -r requirements.txt
```

### GEE authentication

```bash
earthengine authenticate
```

Follow the browser-based OAuth flow. Credentials are stored in `~/.config/earthengine/` — **do not commit credentials to this repository**.

---

## Usage

### 1. Download phenological time series

```bash
python download_pheno_grid.py \
  --grid_shp pyveg/configs/grid.gpkg \
  --output_dir /path/to/gee_exports \
  --start_year 2000 \
  --end_year 2020
```

This submits export tasks to GEE. Monitor progress at https://code.earthengine.google.com/tasks. Expected run time: several days for the full Sahel grid (tasks run on GEE servers).

### 2. Process downloaded imagery

```bash
python scripts/process_images.py \
  --input_dir /path/to/gee_exports \
  --output_dir /path/to/processed
```

### 3. Gap-fill cloudy pixels

```bash
python scripts/gapfill_imagery.py \
  --input_dir /path/to/processed \
  --output_dir /path/to/gapfilled
```

---

## License

MIT — see [LICENSE](LICENSE).

## Citation

If you use this code, please cite:

```
[BibTeX to be added upon publication]
```

## Contact

Rene Arum Lee — rene.arum.lee@gmail.com
