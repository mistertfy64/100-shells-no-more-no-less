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

For the [dashboard](#dashboard), you can stop here: the tables are in `data/gold/` and `data/analysis/`. [gold.sql](schemas/gold.sql) explains the columns.

## Run everything

```sh
uv run scripts/run-pipeline.py
```

This collects the external data if it's missing, builds the bronze, silver and gold tables, and runs the analysis. Add:

- `--refresh` to download the external data again, which takes about 15 minutes
- `--images path/to/cctv_images` to detect the vehicles again, which needs an NVIDIA GPU and takes over an hour

To see the runs in a browser, start Prefect and open http://127.0.0.1:4200:

```sh
uvx --with "opentelemetry-api<1.46" prefect server start
```

[Data_sources.md](scrapers/Data_sources.md) describes the scraped data.

## Dashboard

```sh
uvx streamlit run streamlit/main.py
```

## Image processing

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
