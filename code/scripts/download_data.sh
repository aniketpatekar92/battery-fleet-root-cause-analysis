#!/usr/bin/env bash
# Download the NASA PCoE Randomized Battery Usage Data Set (7 parts, ~1.07 GB) with retries.
# Source: https://data.nasa.gov/dataset/randomized-battery-usage-1-random-walk (parts 1-7 on the same portal)
# Cite: B. Bole, C. Kulkarni, M. Daigle, "Randomized Battery Usage Data Set", NASA Prognostics Data Repository.
# Usage: scripts/download_data.sh [DATA_DIR]   (default ../rca-data, i.e. outside the repo)
set -euo pipefail
DATA_DIR="${1:-$(cd "$(dirname "$0")/.." && pwd)/../rca-data}"
mkdir -p "$DATA_DIR/raw" && cd "$DATA_DIR/raw"
BASE=https://data.nasa.gov/docs/legacy/ames
for f in \
  1.Battery_Uniform_Distribution_Charge_Discharge_DataSet_2Post.zip \
  2.Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post.zip \
  3.Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post.zip \
  4.RW_Skewed_High_40C_DataSet_2Post.zip \
  5.RW_Skewed_High_Room_Temp_DataSet_2Post.zip \
  6.RW_Skewed_Low_40C_DataSet_2Post.zip \
  7.RW_Skewed_Low_Room_Temp_DataSet_2Post.zip ; do
  for try in 1 2 3 4 5 6; do
    if [ -s "$f" ] && unzip -tq "$f" >/dev/null 2>&1; then echo "ok: $f"; break; fi
    echo "downloading $f (try $try)"
    curl -L -sS -m 900 -o "$f" "$BASE/$f" || true
    sleep $((try * 3))
  done
done
for z in *.zip; do unzip -q -n "$z" -d ../unzipped; done
ls ../unzipped/*/data/Matlab/*.mat | wc -l   # expect 28
