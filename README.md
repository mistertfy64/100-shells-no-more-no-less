# Project

cctv

## Build the bronze, silver and gold tables

Works on Windows, macOS and Linux. Run the Windows commands in PowerShell.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then open a new terminal.

   Windows:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   macOS and Linux:
   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Get the code:
   ```sh
   git clone -b development https://github.com/mistertfy64/100-shells-no-more-no-less.git
   cd 100-shells-no-more-no-less
   ```
   If you already have it, run `git switch development` and `git pull` instead.

3. Get `data.zip` from a teammate and save it next to the repository folder, not inside it. Then extract it from the repository root:
   ```sh
   uv run --no-project python -m zipfile -e ../data.zip .
   ```

4. Load the data into bronze:
   ```sh
   uv run scripts/load-bronze.py
   ```
   The first run prints:
   ```text
   camera_counts_raw: loaded 61319 rows from counts.csv
   camera_detections_raw: loaded 518623 rows from detections.csv
   camera_info_raw: loaded 100 rows from cctv_info.csv
   image_quality_raw: loaded 61319 rows from image_quality_cleaned.csv
   image_hashes_raw: loaded 61319 rows from image_hashes.csv
   longdo_events_raw: loaded 900 rows from events-2026.full.csv
   osm_roads_raw: loaded 235289 rows from roads.csv
   open_meteo_hourly_raw: loaded 966 rows from open-meteo-2026-08-25_2026-08-31.csv
   ```
   The tables are saved in `lakehouse/`. Running it again skips files that are already loaded.

5. Build silver from bronze:
   ```sh
   uv run scripts/build-silver.py
   ```
   Run this again whenever bronze changes. For most analysis, use `silver.observations_joined`, which has one row per camera image with its vehicle counts, road, weather and nearby incidents. [silver.sql](schemas/silver.sql) describes every table.

6. Build gold from silver:
   ```sh
   uv run scripts/build-gold.py
   ```
   Run this again whenever silver changes. It also saves each table as a CSV in `data/gold/` for the dashboard. `data.zip` includes those files, so you can work on the dashboard without doing steps 4 to 6. Read the top of [gold.sql](schemas/gold.sql) first: it explains which numbers can be compared.

Each silver build keeps the previous version, so `lakehouse/` grows by about 14 MB. To start fresh, delete `lakehouse/` and repeat steps 4 to 6.

### Detect vehicles again

Optional, since `data.zip` already includes the results. It needs the CCTV images, and about 1 hour 10 minutes on a laptop with an NVIDIA GPU. If it stops, run it again to continue.

```sh
uv run scripts/detect-vehicles.py --images path/to/cctv_images
uv run scripts/hash-images.py --images path/to/cctv_images
```

### Download the external data again

Optional, since `data.zip` already includes it. `counts.csv` and `detections.csv` must be in `data/yolo_new` first. The last command takes about 15 minutes.

```sh
uv run --no-project scrapers/longdo.py --full
uv run --no-project scrapers/open_meteo.py
uv run --no-project scrapers/osm.py
```

See [Data_sources.md](scrapers/Data_sources.md) for what each file contains.

## Image processing and dashboard

Linux only, because the project dependencies include `nvidia-cufile`. On Windows, use WSL.

Setup:
```sh
mkdir -p ./data/raw/initial/100_cameras
./setup.sh
```

Generate mock data:
```sh
uv run scripts/eda/count-vehicles.py
```

Start `streamlit`:
```sh
uv run streamlit run streamlit/main.py
```
