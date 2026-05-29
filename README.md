# GEE Landsat Preprocessing and Download

Scripts for downloading and preprocessing Landsat 7/8/9 time-series imagery from Google Earth Engine (GEE) for tree cover analysis across the Sahel. This repository is the preprocessing companion to:

> **Farmer Managed Natural Regeneration Promotes Expansion of Trees on Croplands in the Sahel** — *Nature Sustainability* (under review)

Downstream analysis code: https://github.com/renel33/landsat_tree_analysis

---

## System requirements

**Operating system:** Linux (tested on Ubuntu 20.04 and 22.04)

**Python:** 3.8 – 3.11 (tested on 3.10.12)

**GEE access required:** A Google Earth Engine account is needed to submit export tasks (free for research — register at https://earthengine.google.com). Downloads run on GEE's servers and land in Google Drive; local disk requirements are modest for the download step itself.

**No non-standard hardware is required.**

**Python package dependencies** (exact versions tested in parentheses):

| Package | Tested version | Purpose |
|---|---|---|
| `earthengine-api` | 0.1.370 | GEE task submission |
| `geemap` | 0.29.7 | GEE helper utilities |
| `rasterio` | 1.3.8 | Raster I/O |
| `geopandas` | 0.13.2 | Grid and vector data |
| `numpy` | 1.24.3 | Array operations |
| `scipy` | 1.10.1 | Array operations |
| `GDAL` | 3.6.4 | Raster warp and mosaic |

---

## Installation

```bash
git clone https://github.com/renel33/gee_landsat_preprocessing_and_download.git
cd gee_landsat_preprocessing_and_download
pip install -r requirements.txt
```

**Typical install time on a normal desktop computer: ~10 minutes** (conda recommended for GDAL).

Using conda:
```bash
conda create -n fmnr_gee python=3.10
conda activate fmnr_gee
conda install -c conda-forge gdal rasterio geopandas
pip install -r requirements.txt
```

Authenticate with GEE (one-time browser login):
```bash
earthengine authenticate
```

Credentials are stored in `~/.config/earthengine/` — **never commit credential files to this repository.**

---

## Demo

The GEE download pipeline submits tasks to remote GEE servers and cannot be run fully offline. However, the image processing scripts (Steps 2–3) can be demonstrated on the small sample imagery included in `demo_data/` (5 sample Landsat tiles from Niger).

**Instructions:**

```bash
python scripts/process_images.py \
    --input_dir demo_data/sample_tiles \
    --output_dir demo_data/output
```

**Expected output:** Processed mosaic GeoTIFFs in `demo_data/output/`, one per tile.

**Expected run time: < 5 minutes on a normal desktop computer (4 cores).**

> Note: the GEE download step (Step 1) requires a GEE account and takes several days for the full Sahel grid running on GEE servers. It cannot be reproduced on a normal desktop.

---

## Repository structure

```
gee_landsat_preprocessing_and_download/
├── pyveg/                          # Core library
│   ├── src/
│   │   ├── gee_interface.py        # GEE authentication and task management
│   │   ├── download_modules.py     # Tile download logic
│   │   ├── pyveg_pipeline.py       # Pipeline orchestration
│   │   ├── image_utils.py          # Image processing utilities
│   │   └── subgraph_centrality.py  # Vegetation connectivity metric
│   └── configs/                    # Collection and coordinate configs
├── scripts/
│   ├── process_images.py           # Mosaic and process downloaded tiles
│   ├── gapfill_imagery.py          # Gap-fill cloudy pixels
│   └── preprocess_grid.py          # Build the 0.1° analysis grid
├── download_pheno_grid.py          # Download phenological time series (main entry point)
├── download_pheno_grid_v2.py       # Version with integrated gap-filling
├── notebooks/                      # Exploratory notebooks
├── requirements.txt
├── LICENSE
└── README.md
```

---

## Instructions for use on your own data

### Step 1 — Submit GEE download tasks

Edit `download_pheno_grid.py`, updating the path variables in the
`if __name__ == "__main__":` block:

```python
grid_shp = '/path/to/your/grid.gpkg'   # 0.1° analysis grid
output_bucket = 'your-google-drive-folder'
start_year = 2000
end_year = 2020
```

Then run:
```bash
python download_pheno_grid.py
```

This submits export tasks to GEE. Monitor at https://code.earthengine.google.com/tasks.
**Expected run time: several days** (tasks run on GEE's servers, not locally).

### Step 2 — Process downloaded imagery

Edit `scripts/process_images.py` (update `input_dir` and `output_dir`), then:
```bash
python scripts/process_images.py
```

### Step 3 — Gap-fill cloudy pixels

```bash
python scripts/gapfill_imagery.py
```

---

## License

MIT — see [LICENSE](LICENSE).

## Citation

```
[BibTeX to be added upon publication]
```

## Contact

Rene Arum Lee — rene.arum.lee@gmail.com
