# Data

What data the project uses, where each part comes from, and the tables the pipeline builds from it.
[METHODS.md](METHODS.md) explains what we do with it: how vehicles are counted, what is left out and why, and how
each analysis works.

## Getting the data

`data.zip` in the repository root holds everything the pipeline produces, apart from the lakehouse.
Extract it from the repository's folder:

```sh
uv run --no-project python -m zipfile -e data.zip .
```

With it you can open the dashboard, or rebuild bronze, silver and gold, without scraping again or
running vehicle detection.

```
data/
├── raw/
│   ├── cctv_info.csv               One row per camera: location in Thai and English, latitude, longitude
│   │                               and image count. Provided by the course instructors
│   ├── image_quality_cleaned.csv   Sharpness, brightness and contrast of every image, and whether it is
│   │                               readable. From scripts/eda/detect-image-quality.py and clean-image-quality.py
│   ├── image_hashes.csv            A hash of each image's pixels, to find cameras that keep sending
│   │                               the same picture. From scripts/hash-images.py
│   ├── bma_rain/                   Daily PDF reports and the hourly rainfall per station
│   ├── longdo/                     Traffic incidents during the camera period
│   ├── osm/roads.csv               Bangkok's roads from OpenStreetMap
│   └── weather/                    Hourly weather from Open-Meteo
├── rfdetr/
│   ├── counts.csv                  One row per image: cars, motorcycles, buses, trucks and total
│   └── detections.csv              One row per vehicle found: class, confidence and box
├── yolo_old/counts.csv             Counts from YOLOv8n, for the model comparison in METHODS.md
├── yolo_new/counts.csv             Counts from YOLO26x, for the model comparison in METHODS.md
├── gold/                           The gold tables as CSV, which the dashboard reads
└── analysis/                       Tables and charts from scripts/analyze.py
```

## CCTV images

About 61,300 images from 100 BMA traffic cameras, 604–631 per camera, from August 25 to 31, 2026. Each camera
takes one image every 10 minutes, mostly from 06:00 to 21:00. The course instructors provided the images and
`cctv_info.csv`.

The images themselves are not in `data.zip`. `scripts/detect-vehicles.py` turns them into `rfdetr/counts.csv`
and `rfdetr/detections.csv`, and `scripts/hash-images.py` into `raw/image_hashes.csv`. To run them again, pass the
image folder to the pipeline with `--images`.

| `counts.csv` column | Meaning |
| --- | --- |
| `camera`, `file` | Camera identifier and image file name. |
| `date`, `time` | When the image was taken, in Bangkok time, from its file name. |
| `car`, `motorcycle`, `bus`, `truck`, `total` | Vehicles found in the image. |

| `detections.csv` column | Meaning |
| --- | --- |
| `camera`, `file`, `date`, `time` | As in `counts.csv`. |
| `class_name` | `car`, `motorcycle`, `bus` or `truck`. |
| `confidence` | The model's confidence, from 0.25 to 1. |
| `x1`, `y1`, `x2`, `y2` | Box corners in pixels, from the top left. |

## Scraped sources

The scrapers in `scrapers/` collect four other sources, for the dates and area the cameras cover. Run them from the
repository root after the vehicle counts exist, because they read the camera period from `rfdetr/counts.csv`.
`scripts/run-pipeline.py` runs them for you when their files are missing.

| Source | What it gives us | How we scrape it | Scraper |
|---|---|---|---|
| [BMA Drainage Department](https://weather.bangkok.go.th/rain/) | Hourly rainfall at 115 rain stations | Reads station names and locations from the map on the front page, requests one PDF report per day from the site's report page, and parses the hourly table in each PDF | `bma_rain.py` |
| [Longdo Traffic](https://traffic.longdo.com/en/download) | Traffic incidents (accidents, breakdowns, floods, closed roads, roadworks) during the camera period | Downloads the annual CSV feed and keeps the events active during the camera period | `longdo.py` |
| [OpenStreetMap](https://www.openstreetmap.org/relation/92277) | Bangkok's roads with name, class, lanes and shape | Queries the Overpass API for every road inside Bangkok's boundary | `osm.py` |
| [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) | Hourly temperature, humidity and cloud cover at six points | Historical Weather API | `open_meteo.py` |

`camera_period.py` is not a source: it gives the other scrapers the first and last camera timestamps.

### BMA rain stations

- **Source:** the Drainage Department of the Bangkok Metropolitan Administration publishes a PDF report per day, with the hourly rainfall at every station. Station locations come from the map on the front page.
- **Collector:** `uv run --no-project scrapers/bma_rain.py`
- **Files:** `data/raw/bma_rain/bma-rain-2026-08-25_2026-08-31.csv` and the daily PDF reports.
- **Coverage:** 18,400 rows from 115 stations, one row per station per hour, from August 25, 06:00 to August 31, 21:00, 2026. About 10 more stations are left out, because the report cuts their names short and they can't be told apart. A blank cell in the report means no rain or no reading, and is saved as 0. The scraper checks that each station's hours add up to the report's daily total.
- **Attribution:** Drainage Department, Bangkok Metropolitan Administration. Reuse terms are unverified.

| Column | Meaning |
| --- | --- |
| `station_code`, `station_name` | Station identifier and English name. |
| `latitude`, `longitude` | Station location in decimal degrees. |
| `hour_start` | Start of the hour in Bangkok time. |
| `rain_mm` | Rainfall in millimetres in the hour from `hour_start`. |

### Longdo Traffic incidents

- **API:** `GET https://event.longdo.com/feed/2026` returns UTF-8 CSV. [Longdo historical downloads](https://traffic.longdo.com/en/download)
- **Collector:** `uv run --no-project scrapers/longdo.py --year 2026 --full`
- **Files:** `data/raw/longdo/events-2026.full.csv` is the response cut down to events active during the camera period. `events-2026.full.json` holds the response's metadata.
- **Coverage:** 900 of the year's 72,501 incident reports across Thailand, of which 600 are in or around Bangkok. `start` and `stop` have no time zone, and we treat them as Bangkok time.
- **Attribution:** Longdo Traffic. Reuse terms for this annual export are unverified.

| Column | Meaning |
| --- | --- |
| `eid` | Event identifier. Strip any leading byte-order mark from this header. |
| `title`, `title_en` | Report title, and English title where given. |
| `description`, `description_en` | Report description, and English description where given. |
| `latitude`, `longitude` | Reported location in decimal degrees. |
| `type` | Longdo's event category, for example 1 breakdown, 3 accident, 6 flood, 15 fire, 19 closed road. |
| `start`, `stop` | When the event started and ended. |
| `contributor` | Who reported it, as Longdo gives it. |

### OpenStreetMap roads

- **API:** `GET https://overpass-api.de/api/interpreter` with Overpass QL in the `data` parameter. The JSON response is turned into CSV. [Overpass QL reference](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL)
- **Collector:** `uv run --no-project scrapers/osm.py`. A full run takes about 15 minutes.
- **File:** `data/raw/osm/roads.csv`
- **Coverage:** 235,289 OSM ways inside [Bangkok's administrative boundary](https://www.openstreetmap.org/relation/92277), one row per way, including paths and footways. Missing tags are blank. The map is as of the last camera date, August 31, 2026 (00:00 UTC).
- **Attribution:** © OpenStreetMap contributors, Open Database License (ODbL). [OSM copyright and licensing](https://www.openstreetmap.org/copyright)

| Column | Meaning |
| --- | --- |
| `osm_way_id` | OpenStreetMap way identifier. |
| `road_class` | OSM `highway` tag, such as `primary`, `residential` or `footway`. |
| `road_name`, `road_name_en` | Road name, and English name where tagged. |
| `ref` | Route or road reference. |
| `lanes`, `lanes_forward`, `lanes_backward` | Lane counts, including each direction where tagged. |
| `oneway` | Direction of travel allowed. |
| `maxspeed` | Speed limit as tagged, which can include units or codes. |
| `surface` | Surface material. |
| `bridge`, `tunnel`, `layer` | Structure, and vertical order. |
| `geometry_wkt` | The road's line in WGS 84 WKT, longitude first. |

### Open-Meteo weather

We use it only for temperature, humidity and cloud cover. Its rainfall often disagrees with the rain stations,
as [METHODS.md](METHODS.md#open-meteo-rainfall) shows.

- **API:** `GET https://archive-api.open-meteo.com/v1/archive` returns JSON for given points, dates, hourly variables and time zone, using the Best Match model. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- **Collector:** `uv run --no-project scrapers/open_meteo.py`
- **Files:** `data/raw/weather/open-meteo-2026-08-25_2026-08-31.csv`, with the `.response.json` and `.metadata.json` beside it.
- **Coverage:** 966 rows across six grid points in the camera area, one row per point per hour, from August 25, 06:00 to August 31, 22:00, 2026, in Bangkok time. Values are estimates for a grid square.
- **Attribution:** Weather data by Open-Meteo, CC BY 4.0. Free API access is for non-commercial use. [Open-Meteo terms](https://open-meteo.com/en/terms)

| Column | Meaning |
| --- | --- |
| `location_id` | Our identifier for the point. |
| `requested_latitude`, `requested_longitude` | Coordinates sent to the API. |
| `grid_latitude`, `grid_longitude` | Coordinates of the grid square the API used. |
| `time_bangkok` | The hour, with the Bangkok offset (`+07:00`). |
| `rain_mm`, `precipitation_mm` | Rain, and all precipitation, in millimetres over the preceding hour. |
| `temperature_c` | Air temperature at 2 m in degrees Celsius. |
| `relative_humidity_pct` | Relative humidity at 2 m in percent. |
| `cloud_cover_pct` | Total cloud cover in percent. |

## Tables

The pipeline loads the files above into a DuckLake catalog in `lakehouse/`, in three layers. Each layer is
rebuilt from the one before, so a mistake in one can be fixed without collecting the data again.

```
data/raw, data/rfdetr ──► bronze ──► silver ──────────────► gold ──► dashboard, analysis
  (CSV files)             (raw copy)  (typed, cleaned, joined)  (one table per use)
```

Row counts are from the current build.

### Bronze: a raw copy

[bronze.sql](schemas/bronze.sql) · loaded by `scripts/load-bronze.py`

Every source column is kept as text, in the same order as the file. Four more columns record where each row came
from: `source_file`, `source_row_number`, `file_sha256` and `ingested_at`. A file that hasn't changed is skipped. A
changed file is loaded next to its earlier version, so bronze keeps every version. For example, the detection
tables hold the YOLOv8n, YOLO26x and RF-DETR results, and silver uses only the latest.

| Table | Source file | One row per | Rows |
|---|---|---|---|
| `camera_counts_raw` | `rfdetr/counts.csv` | image, per version | 183,957 (3 versions of 61,319) |
| `camera_detections_raw` | `rfdetr/detections.csv` | vehicle found, per version | 1,618,833 (3 versions) |
| `camera_info_raw` | `raw/cctv_info.csv` | camera | 100 |
| `image_quality_raw` | `raw/image_quality_cleaned.csv` | image | 61,319 |
| `image_hashes_raw` | `raw/image_hashes.csv` | image | 61,319 |
| `longdo_events_raw` | `raw/longdo/events-*.full.csv` | incident report | 900 |
| `osm_roads_raw` | `raw/osm/roads.csv` | OSM way | 235,289 |
| `bma_rain_raw` | `raw/bma_rain/bma-rain-*.csv` | rain station per hour | 18,400 |
| `open_meteo_hourly_raw` | `raw/weather/open-meteo-*.csv` | weather point per hour | 966 |

### Silver: typed and cleaned

[silver.sql](schemas/silver.sql) · built by `scripts/build-silver.py`, which checks the result before keeping it

Columns get their types, every timestamp is in Bangkok time, and only the latest version of each file is used.
[METHODS.md](METHODS.md#what-we-leave-out-and-why) explains each cleaning rule and its evidence.

| Table | One row per | Rows | What changes from bronze |
|---|---|---|---|
| `observations` | image | 61,319 | Counts are recounted from `detections`, and are empty for the 1,144 images that are unreadable or repeated, with the reason in `problem` |
| `detections` | vehicle in a usable image | 824,361 | Only usable images. When one vehicle has two boxes, only the more confident is kept |
| `observations_joined` | image | 61,319 | `observations` with its camera, road, rain, weather and short incidents within 500 m |
| `cameras` | camera | 100 | Each camera's road, nearest rain station and nearest weather point |
| `roads` | road | 135,593 | Only roads that cars use, with lanes and speed limits as numbers |
| `rain` | rain station per hour | 18,400 | Typed |
| `weather` | weather point per hour | 966 | Without Open-Meteo's rainfall |
| `incidents` | incident report in or around Bangkok | 600 | Only reports in a box around Bangkok |
| `camera_incidents` | incident within 500 m of a camera | 136 | Distance in metres |

### Gold: ready to use

[gold.sql](schemas/gold.sql) · built by `scripts/build-gold.py`, which also saves each table as a CSV in `data/gold/`

The dashboard and `scripts/analyze.py` read these tables only.

**`camera_hourly`**: one row per camera per hour with at least 4 usable images. 10,103 rows.

| Column | Meaning |
| --- | --- |
| `camera_id`, `hour_start` | The camera, and the start of the hour in Bangkok time. |
| `hour_of_day` | 0–23. |
| `is_weekend` | Saturday or Sunday. |
| `is_night` | From 19:00, when the model misses more vehicles. |
| `is_wet` | At least 1 mm of rain at the nearest station, when the model may miss vehicles. |
| `images` | Usable images in the hour. |
| `vehicles`, `car`, `motorcycle`, `bus`, `truck` | Average vehicles per image. |
| `queued` | Average vehicles per image with at least two others close by. 15 or more is crowded. |
| `rain_mm` | Rain at the nearest station in the hour. |
| `traffic_index` | `vehicles` divided by the camera's average before 19:00. Shows when a camera is busy. |
| `vs_usual` | `vehicles` divided by the camera's average at the same hour on every day. Compares days. |

**`city_hourly`**: one row per hour, averaged over the cameras with data. 102 rows. Columns `hour_start`,
`hour_of_day`, `is_weekend`, `is_night`, `cameras` (how many had data), and the averages of `traffic_index`,
`vs_usual` and `rain_mm`.

**`camera_summary`**: one row per camera. 100 rows.

| Column | Meaning |
| --- | --- |
| `camera_id`, `location` | The camera and its description. |
| `latitude`, `longitude` | Where it is. |
| `facing` | Roughly where it points, in degrees clockwise from north. Missing where its description is unclear. |
| `road_name`, `road_class` | The road it watches. |
| `daytime_vehicles` | Average vehicles per image before 19:00. |
| `car_share`, `motorcycle_share`, `bus_share`, `truck_share` | Share of its vehicles of each type. |
| `busiest_hour` | Its busiest weekday hour before 19:00, leaving out wet hours. |
| `weekend_change` | Vehicles at weekends compared with weekdays at the same hours, leaving out wet hours. -0.2 means 20% fewer. |

**`camera_roads`**: the road within 400 m of each camera, for drawing on the map. 842 rows. Where cameras on a road
are closer together, each part belongs to its nearest camera. `path` is a list of `[longitude, latitude]`.

**`incidents`**: one row per accident or breakdown in Bangkok, with repeated reports removed. 299 rows. Columns
`incident_id`, `kind` (`accident` or `breakdown`), `title`, `latitude`, `longitude`, `started_at`, `hour_of_day` and
`is_weekend`.

### Analysis results

`scripts/analyze.py` reads gold, and saves a CSV and a chart in `data/analysis/` for each analysis.
[METHODS.md](METHODS.md#how-each-analysis-works) explains how each one is calculated.

| File | What it holds |
|---|---|
| `bottlenecks` | For each camera, the share of weekday hours that are crowded, overall and at 11:00–14:59 |
| `weekend_places` | For each camera, vehicles at 11:00–14:59 on weekdays and at weekends |
| `trucks` | Share of vehicles that are trucks in each weekday hour |
| `weekday_weekend` | `traffic_index` in each hour on weekdays and at weekends |
| `camera_groups`, `camera_group_hours`, `group_count_choices` | The K-means groups, their average day, and the scores for 2 to 6 groups |
| `incidents` | Weekday accidents and breakdowns in each hour, next to `traffic_index` |
