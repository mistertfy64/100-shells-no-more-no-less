# Project

cctv

## Setup

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), the tool that runs our Python scripts.

   Windows (PowerShell):
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
   macOS and Linux:
   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Clone this repository and switch to the `development` branch.

3. Get `data.zip` from a teammate, save it next to this repository's folder, and extract it from inside the folder:
   ```sh
   uv run --no-project python -m zipfile -e ../data.zip .
   ```

For the dashboard, you can stop here: the tables are in `data/gold/` and `data/analysis/`. [gold.sql](schemas/gold.sql) explains the columns.

## Rebuild the tables

Run these in order:

```sh
uv run scripts/load-bronze.py
uv run scripts/build-silver.py
uv run scripts/build-gold.py
uv run scripts/analyze.py
```

## Collect the data again

Not needed if you have `data.zip`. Vehicle detection needs the CCTV images and an NVIDIA GPU.

```sh
uv run scripts/detect-vehicles.py --images path/to/cctv_images
uv run scripts/hash-images.py --images path/to/cctv_images
uv run --no-project scrapers/longdo.py --full
uv run --no-project scrapers/osm.py
uv run --no-project scrapers/open_meteo.py
uv run scrapers/bma_rain.py
```

[Data_sources.md](scrapers/Data_sources.md) describes the scraped data.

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
