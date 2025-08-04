#!/bin/bash
for manifest in manifests/*.json; do
  echo "Uploading $manifest..."
  earthengine upload image --manifest "$manifest"
done