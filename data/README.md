# Data

The data was pulled from NASA: the NASA Prognostics Center of Excellence (PCoE) Randomized Battery Usage Data Set, NASA Ames (Bole, Kulkarni, Daigle, PHM Society 2014).

- Dataset catalog: https://data.nasa.gov/dataset/randomized-battery-usage-1-random-walk
- NASA PCoE Data Set Repository: https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/

The raw NASA dataset (about 1.07 GB, 7 zips) is not in this repo, because of GitHub's file size limits. A full copy is in this Google Drive folder, viewable by anyone with the link:

https://drive.google.com/drive/folders/1Y4ZDnTh2un7YoJUV-nQY2l7dSCa3vM_N?usp=sharing

In that folder, zips 4, 5 and 6 are whole. Zips 1, 2, 3 and 7 are split into 95 MiB parts named `<zip>.partNN`. Rejoin them, then verify with sha256 against the table below.

macOS / Linux:

```bash
cat <zip>.part* > <zip>
sha256sum <zip>       # Linux
shasum -a 256 <zip>   # macOS
```

Windows (`cmd`):

```bat
copy /b part00+part01+... <zip>
certutil -hashfile <zip> SHA256
```

`<zip>.part*` expands in name order (`part00`, `part01`, ...), which is the right order when `NN` is zero-padded. On Windows, list the parts in that same order inside `copy /b`.

## Zip files

| # | File | Size (bytes) | SHA-256 | Parts |
|---|---|---:|---|---|
| 1 | `1.Battery_Uniform_Distribution_Charge_Discharge_DataSet_2Post.zip` | 446,404,182 | `b4bdaf590b45c2e784174d1ad6e1556cac7b806fe5c0472092112fba46e96675` | 5 |
| 2 | `2.Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post.zip` | 120,125,009 | `18bf47337577e07872919327a6ee994adc59e33fd2901d69c5911c26102837b8` | 2 |
| 3 | `3.Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post.zip` | 140,923,718 | `4e757b8b4e574202c32702000e1002f7a235d1c83a5729cef584ce528f3a4859` | 2 |
| 4 | `4.RW_Skewed_High_40C_DataSet_2Post.zip` | 59,243,451 | `8a185df53223ec4c6f1178890164b94461bf91a9e39a4426fe0d755dcb062498` | whole |
| 5 | `5.RW_Skewed_High_Room_Temp_DataSet_2Post.zip` | 89,847,431 | `ad7feba63b1e1d1a3ac87b86f5918725a124538e0438dfe7253e705a39937f75` | whole |
| 6 | `6.RW_Skewed_Low_40C_DataSet_2Post.zip` | 94,436,415 | `808a6cc9a54b7448896879253603f1e02893d723e230793fa38921e871e35784` | whole |
| 7 | `7.RW_Skewed_Low_Room_Temp_DataSet_2Post.zip` | 114,796,907 | `1afd0cef68ac593ce696da955be10f25889ffb7464afe9b130e95cf7618601f8` | 2 |

## Official download

You can also download the zips with:

```bash
bash code/scripts/download_data.sh
```

or, from the `code/` directory:

```bash
python -m fleetrca.cli download
```

Both use the NASA base URL `https://data.nasa.gov/docs/legacy/ames` and the seven filenames in the table above. The catalog page is not itself a zip URL. The files are requested at:

1. `https://data.nasa.gov/docs/legacy/ames/1.Battery_Uniform_Distribution_Charge_Discharge_DataSet_2Post.zip`
2. `https://data.nasa.gov/docs/legacy/ames/2.Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post.zip`
3. `https://data.nasa.gov/docs/legacy/ames/3.Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post.zip`
4. `https://data.nasa.gov/docs/legacy/ames/4.RW_Skewed_High_40C_DataSet_2Post.zip`
5. `https://data.nasa.gov/docs/legacy/ames/5.RW_Skewed_High_Room_Temp_DataSet_2Post.zip`
6. `https://data.nasa.gov/docs/legacy/ames/6.RW_Skewed_Low_40C_DataSet_2Post.zip`
7. `https://data.nasa.gov/docs/legacy/ames/7.RW_Skewed_Low_Room_Temp_DataSet_2Post.zip`

## What is in `data/`

- `results/` holds the pipeline outputs: CSVs, plots, playbooks, and `results/REPORT.md`.
- `rca-run.log` is the real run log.
- `data-check/` holds the parse-validation scripts and output (`parse_check.py`, `parse_check.out`, `q2.py`).
- The per-cell step tables (`results/steps/*.csv.gz`, about 62 MB) were left out because they are rebuilt from the raw data.
