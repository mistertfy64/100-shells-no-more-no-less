# Scraped sources

These scrapers collect four other sources, for the dates and area the cameras cover. Run them from the
repository root after the vehicle counts exist, because they read the camera period from `data/rfdetr/counts.csv`.
`scripts/run-pipeline.py` runs them for you when their files are missing.

| Source | What it gives us | How we scrape it | Scraper |
|---|---|---|---|
| [BMA Drainage Department](https://weather.bangkok.go.th/rain/) | Hourly rainfall at 115 rain stations | Reads station names and locations from the map on the front page, requests one PDF report per day from the site's report page, and parses the hourly table in each PDF | `bma_rain.py` |
| [Longdo Traffic](https://traffic.longdo.com/en/download) | Traffic incidents (accidents, breakdowns, floods, closed roads, roadworks) during the camera period | Downloads the annual CSV feed and keeps the events active during the camera period | `longdo.py` |
| [OpenStreetMap](https://www.openstreetmap.org/relation/92277) | Bangkok's roads with name, class, lanes and shape | Queries the Overpass API for every road inside Bangkok's boundary | `osm.py` |
| [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api) | Hourly temperature, humidity and cloud cover at six points | Historical Weather API | `open_meteo.py` |

`camera_period.py` is not a source: it gives the other scrapers the first and last camera timestamps.

## BMA rain stations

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

## Longdo Traffic incidents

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

## OpenStreetMap roads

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

## Open-Meteo weather

We use it only for temperature, humidity and cloud cover. Its rainfall often disagrees with the rain stations,
as [schemas/README.md](../schemas/README.md#open-meteo-rainfall) shows.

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
