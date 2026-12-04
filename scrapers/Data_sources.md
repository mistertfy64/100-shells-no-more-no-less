# External data sources

Run the commands from the repository root. The four collectors use public HTTP endpoints. Paths below are relative to the repository root.

## Longdo Traffic historical incidents

- **API** — `GET https://event.longdo.com/feed/2026` returns UTF-8 CSV. [Longdo historical downloads](https://traffic.longdo.com/en/download)
- **Collector** — `python scrapers/longdo.py --year 2026 --full`
- **Files** — `data/raw/longdo/events-2026.full.csv` is the CSV response cut down to events active between the first and last timestamps in `data/yolo_new/counts.csv` and `data/yolo_new/detections.csv`, which must exist first. `events-2026.full.json` in the same directory contains response metadata. The optional `.sample.raw` preview may end mid-record.
- **Coverage** — The saved file contains 900 of the year's 72,501 incident reports across Thailand. The CCTV study uses August 25–31, 2026. Confirm the timezone of the event fields before matching by hour.
- **Attribution** — Longdo Traffic. Reuse terms for this specific annual export are unverified.

| CSV column | Meaning |
| --- | --- |
| `eid` | Event identifier. Strip any leading byte-order mark from this header. |
| `title`, `title_en` | Report title and English title where provided. |
| `description`, `description_en` | Report description and English description where provided. |
| `latitude`, `longitude` | Reported event location in decimal degrees. |
| `type` | Event category as supplied by Longdo. |
| `start`, `stop` | Event start and end timestamps without an explicit UTC offset. |
| `contributor` | Contributor value as supplied by Longdo. |

## OpenStreetMap roads

- **API** — `GET https://overpass-api.de/api/interpreter` with Overpass QL in the `data` parameter. It returns JSON, which the collector parses in memory and exports as CSV. [Overpass QL reference](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL)
- **Collector** — `python scrapers/osm.py`
- **File** — `data/raw/osm/roads.csv`
- **Coverage** — 235,289 unique OSM ways selected using [Bangkok’s administrative boundary](https://www.openstreetmap.org/relation/92277). One row represents an OSM way. The export includes all selected `highway` classes, including paths and footways. Missing tags are blank. The map snapshot is from the last camera date, August 31, 2026 (00:00 UTC). A full run takes about 15 minutes.
- **Attribution** — © OpenStreetMap contributors, Open Database License (ODbL). [OSM copyright and licensing](https://www.openstreetmap.org/copyright)

| CSV column | Meaning |
| --- | --- |
| `osm_way_id` | Unique OpenStreetMap way identifier. |
| `road_class` | OSM `highway` tag, such as `primary`, `residential`, or `footway`. |
| `road_name`, `road_name_en` | Road name and English name where tagged. |
| `ref` | Route or road reference as tagged. |
| `lanes`, `lanes_forward`, `lanes_backward` | Lane counts as tagged, including direction-specific counts where available. |
| `oneway` | Direction of permitted travel as tagged. |
| `maxspeed` | Speed limit as tagged. Values can include units or nonnumeric codes. |
| `surface` | Surface material as tagged. |
| `bridge`, `tunnel`, `layer` | Structure and relative vertical ordering tags. |
| `geometry_wkt` | WGS 84 line geometry in WKT with longitude first. |

## Bangkok rain stations

- **Source** — the Drainage Department of the Bangkok Metropolitan Administration publishes a PDF report per day, with the hourly rainfall at every station. Station locations come from the map on the front page. [Rain stations](https://weather.bangkok.go.th/rain/)
- **Collector** — `uv run scrapers/bma_rain.py`
- **Files** — `data/raw/bma_rain/bma-rain-2026-08-25_2026-08-31.csv` and the daily PDF reports.
- **Coverage** — 18,400 rows from 115 stations, with one row per station per hour from August 25, 06:00 through August 31, 21:00, 2026. About 10 more stations are left out, because the report cuts their names short and they can't be told apart. A blank cell in the report means no rain or no reading, and is saved as 0.
- **Attribution** — Drainage Department, Bangkok Metropolitan Administration. Reuse terms are unverified.

| CSV column | Meaning |
| --- | --- |
| `station_code`, `station_name` | Station identifier and English name. |
| `latitude`, `longitude` | Station location in decimal degrees. |
| `hour_start` | Start of the hour in Bangkok time. |
| `rain_mm` | Rainfall in millimetres in the hour from `hour_start`. |

## Open-Meteo historical weather

Only used for temperature, humidity and cloud cover. Its rainfall often disagrees with the camera images and the rain stations.


- **API** — `GET https://archive-api.open-meteo.com/v1/archive` returns JSON for requested coordinates, dates, hourly variables, and timezone. The collector requests the Best Match model selection. [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- **Collector** — `python scrapers/open_meteo.py`
- **Files** — `data/raw/weather/open-meteo-2026-08-25_2026-08-31.csv` with matching `.response.json` and `.metadata.json` files.
- **Coverage** — 966 rows across six weather grid locations in the CCTV study area, with one row per location per hour from August 25, 06:00 through August 31, 22:00, 2026 in Asia/Bangkok. The range follows the camera timestamps in `data/yolo_new/counts.csv` and `data/yolo_new/detections.csv`. Values are gridded estimates.
- **Attribution** — Weather data by Open-Meteo, CC BY 4.0. Free API access is for non-commercial use. [Open-Meteo terms](https://open-meteo.com/en/terms)

| CSV column | Meaning |
| --- | --- |
| `location_id` | Collector-assigned weather location identifier. |
| `requested_latitude`, `requested_longitude` | Coordinates sent to the API, in decimal degrees. |
| `grid_latitude`, `grid_longitude` | Weather grid coordinates returned by the API, in decimal degrees. |
| `time_bangkok` | Hourly timestamp with the Bangkok UTC offset (`+07:00`). |
| `rain_mm` | Liquid rainfall in millimetres over the preceding hour. |
| `precipitation_mm` | Total precipitation in millimetres over the preceding hour. |
| `temperature_c` | Air temperature at 2 m in degrees Celsius. |
| `relative_humidity_pct` | Relative humidity at 2 m in percent. |
| `cloud_cover_pct` | Total cloud cover in percent. |
