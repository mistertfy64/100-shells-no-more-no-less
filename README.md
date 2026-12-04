# Project

cctv

## Build the bronze tables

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

4. Load the data:
   ```sh
   uv run scripts/load-bronze.py
   ```
   The first run prints:
   ```text
   camera_counts_raw: loaded 61319 rows from counts.csv
   camera_detections_raw: loaded 266140 rows from detections.csv
   longdo_events_raw: loaded 900 rows from events-2026.full.csv
   osm_roads_raw: loaded 235289 rows from roads.csv
   open_meteo_hourly_raw: loaded 966 rows from open-meteo-2026-08-25_2026-08-31.csv
   ```
   The tables are saved in `lakehouse/`. Running it again skips files that are already loaded.

### Download the external data again

Optional, since `data.zip` already includes it. `counts.csv` and `detections.csv` must be in `data/raw` first. The last command takes about 15 minutes.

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
