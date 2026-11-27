# Project

cctv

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
