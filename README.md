# Bangkok CCTV Traffic

What can 100 traffic cameras tell us about when and where Bangkok's roads get busy?
This project turns about 61,000 raw CCTV images from August 25–31, 2026 into hourly
traffic data, joins it with rainfall, incidents, weather and road maps scraped from four
other sources, and shows the results on a dashboard.

Course project for 2110403 Data Science and Data Engineering (CEDT), 2026/1.

## Project components

| Requirement | What we built | Where |
|---|---|---|
| Web scraping (3+ sources) | Four sources: BMA rain stations (PDF reports), Longdo Traffic incidents, OpenStreetMap roads (Overpass API), Open-Meteo weather | `scrapers/` |
| Data engineering | Vehicle detection with RF-DETR, a bronze / silver / gold lakehouse in DuckLake with data quality checks, and a Prefect flow that runs every step end to end | `scripts/`, `schemas/` |
| Data science | Places that are crowded most often, places busier at weekends, truck share by hour, weekday vs weekend traffic, K-means clustering of cameras by their busy hours, and incidents vs traffic | `scripts/analyze.py` |
| BI dashboard | Streamlit app with an overview, an interactive traffic map that plays through the day, and an insights page | `streamlit/` |
| Insights | See [Insights](#insights) | `data/analysis/`, the Insights page |

## How the data flows

```
CCTV images ──► detect-vehicles.py ──► counts & detections ─┐
            └─► hash-images.py ──────► image hashes ────────┤
scrapers/ ──► rain, incidents, roads, weather ──────────────┤
                                                            ▼
             load-bronze.py ──► bronze ──► build-silver.py ──► silver
                                       ──► build-gold.py ──► gold ──► analyze.py ──► data/analysis/
                                                              └──────────────────────► dashboard
```

- **Bronze** keeps a raw copy of every source file as text, plus the file name, row number, file hash and
  load time. A file that hasn't changed is skipped, so loading again is safe.
- **Silver** sets types, converts every timestamp to Bangkok time, and removes images that are unreadable or
  repeated (a camera that stops updating keeps sending the same picture). It also matches each camera to
  its nearest OSM road and nearest rain station. Seven checks must pass, otherwise the old silver tables are kept.
- **Gold** builds the tables the dashboard and the analysis read, one row per camera per hour. Cameras see
  different amounts of road, so counts are compared through `traffic_index` (vehicles compared with the same
  camera's daytime average) and `queued` (vehicles with at least two others close by: under 6 is a clear road,
  15 or more is crowded). Five more checks guard these tables.

Each folder has a README with the details:

| Folder | Its README explains |
|---|---|
| [`scrapers/`](scrapers/README.md) | Each scraped source: how we collect it, its columns, coverage and attribution |
| [`scripts/`](scripts/README.md) | The pipeline steps, how vehicles are counted and why we chose RF-DETR, how each analysis works, and the early experiments |
| [`schemas/`](schemas/README.md) | Every table in bronze, silver and gold, the traffic measures, everything we leave out and why with the evidence, and the checks that stop a bad build |
| [`streamlit/`](streamlit/README.md) | The dashboard pages, colours and levels |

The scrapers only collect the dates and area the cameras cover, so they run after the vehicle counts.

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

2. Clone this repository, and extract the data from inside the repository's folder:
   ```sh
   uv run --no-project python -m zipfile -e data.zip .
   ```
   This creates `data/` with the scraped data, the vehicle counts, and the gold and analysis tables,
   so you don't need to scrape again or run RF-DETR, which needs an NVIDIA GPU and over an hour.
   [What's in data.zip](#whats-in-datazip) lists the files.

For the [dashboard](#dashboard), you can stop here.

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

## Dashboard

```sh
uvx streamlit run streamlit/main.py
```

The dashboard is in Thai and has three pages:

- **ภาพรวม (Overview)**: the busiest hours across the city, the roads that are crowded most often, and a heatmap of when each place is crowded
- **แผนที่จราจร (Traffic map)**: the road near each camera, coloured by how crowded it is. Pick a day and hour or press play to watch the day go by, see drops where it rained, compare a road with the same hour on other days, or show incidents from Longdo
- **Insights**: the insights below, with their charts and a map of the most crowded places

A toggle at the top right switches between light and dark mode. [streamlit/README.md](streamlit/README.md) explains
each page, the colours and the levels.

## Insights

From hours before dark (06:00–18:59) with under 1 mm of rain, because after dark and through a wet lens the model can
miss vehicles. A road counts as crowded when an image has 15 or more vehicles queued close together.
[schemas/README.md](schemas/README.md#what-we-leave-out-and-why) explains both rules, and
[scripts/README.md](scripts/README.md#how-each-analysis-works) how each insight is calculated.

1. **Traffic jams are concentrated in 11 places, and last all day.** On weekdays, 11 of 100 places are crowded in at
   least half of the daytime hours, and every one of them is still crowded at 11:00–14:59, not only in the rush hours.
   The worst are Bukkhalo junction on Charoen Nakhon Road (100% of hours), Thiam Ruam Mit junction (98%),
   Ratchada–Narathiwat junction (93%) and Ratchada–Lat Phrao junction (92%). Another 42 places are never crowded.
   *Use:* fixing signal timing or sending traffic officers to these few places would help more than measures across
   the whole city. Most of them are junctions, so part of the queue is vehicles waiting at red lights.
2. **Weekends aren't quieter everywhere.** At 11:00–14:59, 35 of 100 places have more vehicles at weekends than on
   weekdays, and 11 have at least 10% more, such as Phra Athit Road near Khao San Road (+17%) and Chatuchak Park (+15%),
   probably because of the weekend market. *Use:* weekend road works should avoid market and tourist areas.
   With only two weekend days, small differences at one place may be chance.
3. **Trucks avoid the rush hours, and fill the middle of the day.** On weekdays, trucks are 5% of vehicles at 07:00 and
   at 18:00, and 6% at 17:00, but 11% at 10:00, about twice as many. *Use:* measures against the effects of trucks, such as road wear
   and dust, should target the middle of the day. The model sometimes labels pickups and SUVs as trucks, but that
   wouldn't change with the hour like this.

The data also shows what everyone knows: weekday traffic peaks at 07:00 and 17:00, and weekend mornings have
47% fewer vehicles. That it matches tells us the counts from the images can be trusted.

## Data

### CCTV images

About 61,300 images from 100 BMA traffic cameras, 604–631 per camera, from August 25 to 31, 2026.
Each camera takes one image every 10 minutes, mostly from 06:00 to 21:00. The images and `cctv_info.csv`, the location of each
camera, were provided by the course instructors.

### What's in data.zip

`data.zip` holds everything the pipeline produces, apart from the lakehouse and the CCTV images. With it you can
open the dashboard, or rebuild bronze, silver and gold, without scraping again or running vehicle detection.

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
├── yolo_old/counts.csv             Counts from YOLOv8n, for the model comparison in scripts/README.md
├── yolo_new/counts.csv             Counts from YOLO26x, for the model comparison in scripts/README.md
├── gold/                           The gold tables as CSV, which the dashboard reads
└── analysis/                       Tables and charts from scripts/analyze.py
```

### Scraped sources

| Source | What it gives us | How we scrape it | Scraper |
|---|---|---|---|
| [BMA Drainage Department](https://weather.bangkok.go.th/rain/) | Hourly rainfall at 115 rain stations | Reads station names and locations from the map on the front page, requests one PDF report per day from the site's report page, and parses the hourly table in each PDF | `bma_rain.py` |
| [Longdo Traffic](https://traffic.longdo.com/en/download) | 900 traffic incident reports across Thailand during the camera period, 600 of them in Bangkok. We use the 299 accidents and breakdowns left after removing repeated reports | Downloads the annual CSV feed and keeps the events active during the camera period | `longdo.py` |
| [OpenStreetMap](https://www.openstreetmap.org/relation/92277) | 235,289 roads in Bangkok with name, class, lanes and shape | Queries the Overpass API for every road inside Bangkok's boundary | `osm.py` |
| [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) | Hourly temperature, humidity and cloud cover at six points | Historical Weather API | `open_meteo.py` |

[scrapers/README.md](scrapers/README.md) lists every column, the coverage and the attribution of each source.
We use the BMA stations for rain, because Open-Meteo's rainfall often disagrees with the camera images.

### Vehicle detection

We first counted vehicles with YOLOv8n, then YOLO26x, and finally RF-DETR Large, which finds the most vehicles,
especially at night and motorcycles. [scripts/README.md](scripts/README.md#choosing-a-detection-model) compares the three.

## Folder structure

```
├── scrapers/
│   ├── README.md              Each source: how it is collected, its columns, coverage and attribution
│   ├── bma_rain.py            Rainfall per station per hour, from the BMA's daily PDF reports
│   ├── longdo.py              Traffic incidents from Longdo, cut to the camera period
│   ├── osm.py                 Bangkok's roads from OpenStreetMap, as of the last camera date
│   ├── open_meteo.py          Hourly weather for six points in the camera area
│   └── camera_period.py       First and last camera timestamps, which the other scrapers use as their date range
├── scripts/
│   ├── README.md              The pipeline steps, vehicle detection, how each analysis works, early experiments
│   ├── run-pipeline.py        Prefect flow that runs every step below in order
│   ├── detect-vehicles.py     Finds cars, motorcycles, buses and trucks in every image with RF-DETR Large
│   ├── hash-images.py         Hashes each image's pixels, to find repeated pictures from stuck cameras
│   ├── load-bronze.py         Loads the raw CSV files into the bronze tables
│   ├── build-silver.py        Cleans and joins bronze into silver, then runs its checks
│   ├── build-gold.py          Builds the gold tables from silver, runs its checks, and saves them to data/gold/
│   ├── analyze.py             Clustering and comparisons, saved as tables and charts in data/analysis/
│   ├── eda/                   Early experiments: image quality, OCR of timestamps, and YOLO, which RF-DETR replaced
│   └── setup/                 Early experiment: checks which images show a timestamp (run by setup.sh)
├── schemas/
│   ├── README.md              Every table, the traffic measures, what is left out and why, and the checks
│   ├── bronze.sql             Raw tables, one per source file
│   ├── silver.sql             Typed and cleaned tables
│   └── gold.sql               Tables for the dashboard and analysis, with what each column means
├── streamlit/
│   ├── README.md              The dashboard pages, colours and levels
│   ├── main.py                Entry point: page navigation and the dark mode toggle
│   ├── overview.py            Overview page
│   ├── traffic_map.py         Traffic map page
│   ├── insights.py            Insights page
│   └── common.py              Shared data loading, map and colour helpers
├── .streamlit/config.toml     Dashboard theme
├── pyproject.toml, uv.lock    Python dependencies of the early experiments in scripts/eda/. The other scripts
│                              list their own at the top, and uv installs them when they run
├── data.zip                   All the data below. Extract it to create data/
│
│   Created by extracting data.zip or running the pipeline, not in Git:
├── data/                      See What's in data.zip above
└── lakehouse/                 The DuckLake catalog and its files, created by the pipeline
```

## Limitations

- The model misses more vehicles after dark, and may when rain wets the lens, so the insights use 06:00–18:59 with under 1 mm of rain. We can't say how rain affects traffic.
- Cameras see different amounts of road, so we compare each camera with itself rather than compare raw counts.
- A crowded road can also be a red light, because a single image can't tell the two apart.
- Seven days of data are enough for daily patterns, but not for trends across weeks.
- Accidents and breakdowns reported to Longdo don't rise and fall with traffic by hour, so we couldn't tell whether traffic makes them more likely.
