import os
import json

gcs_bucket = "gee_upload_renel33"  # Replace with your GCS bucket name
output_folder = "manifests"
asset_path_base = "projects/renearumlee/assets/sahel_tree_cover_trend"

os.makedirs(output_folder, exist_ok=True)

for filename in os.listdir("/mnt/sdd/trend_tifs"):
    if filename.endswith(".tif"):
        base = os.path.splitext(filename)[0]

        # Define the manifest structure
        manifest = {
            "name": f"{asset_path_base}/{base}",
            "tilesets": [
                {
                    "sources": [
                        {
                            "uris": [f"gs://{gcs_bucket}/gee_uploads/{filename}"]
                        }
                    ]
                }
            ],
            "bands": [
                {"id": "b1", "tileset_band_index": 0},
                {"id": "b2", "tileset_band_index": 1},
                {"id": "b3", "tileset_band_index": 2},
                {"id": "b4", "tileset_band_index": 3},
                {"id": "b5", "tileset_band_index": 4}
            ]
        }

        # Write the manifest to a JSON file
        with open(f"{output_folder}/{base}.json", "w") as f:
            json.dump(manifest, f, indent=2)
        