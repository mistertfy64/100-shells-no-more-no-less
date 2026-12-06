# Lakehouse: bronze, silver and gold

The pipeline loads the files above into a DuckLake catalog in `lakehouse/`, in three layers. Each layer is
rebuilt from the one before, so a mistake in one can be fixed without collecting the data again.

```
data/raw, data/rfdetr ──► bronze ──► silver ──────────────► gold ──► dashboard, analysis
  (CSV files)             (raw copy)  (typed, cleaned, joined)  (one table per use)
```

Row counts are from the current build.

Every number here comes from the lakehouse or `data/` built by the pipeline. To check one, rebuild with
`uv run scripts/run-pipeline.py` and query the tables named next to it.

## Bronze: a raw copy

[bronze.sql](bronze.sql) · loaded by `scripts/load-bronze.py`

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

## Silver: typed and cleaned

[silver.sql](silver.sql) · built by `scripts/build-silver.py`, which checks the result before keeping it

Columns get their types, every timestamp is in Bangkok time, and only the latest version of each file is used.
[What we leave out, and why](#what-we-leave-out-and-why) explains each cleaning rule and its evidence.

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

## Gold: ready to use

[gold.sql](gold.sql) · built by `scripts/build-gold.py`, which also saves each table as a CSV in `data/gold/`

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
| `facing` | Roughly where it points, in degrees clockwise from north. We set it by hand from each camera's description, for 56 cameras. Missing where the description is unclear. |
| `road_name`, `road_class` | The road it watches. |
| `daytime_vehicles` | Average vehicles per image before 19:00. |
| `car_share`, `motorcycle_share`, `bus_share`, `truck_share` | Share of its vehicles of each type. |
| `busiest_hour` | Its busiest weekday hour before 19:00, leaving out wet hours. |
| `weekend_change` | Vehicles at weekends compared with weekdays at the same hours, leaving out wet hours. -0.2 means 20% fewer. |

**`camera_roads`**: the road within 400 m of each camera, for drawing on the map. 842 rows, for 99 cameras. Every
main road with the camera's road name is cut into parts of about 20 m, and each part within 400 m of a camera
belongs to the nearest one, so where cameras on a road are close together they share it. Parts next to each other
are joined back into one line. `path` is a list of `[longitude, latitude]`.

**`incidents`**: one row per accident or breakdown in Bangkok, with repeated reports removed. 299 rows. Columns
`incident_id`, `kind` (`accident` or `breakdown`), `title`, `latitude`, `longitude`, `started_at`, `hour_of_day` and
`is_weekend`.

## Measuring traffic

Each camera takes one image every 10 minutes, so an hour has about 6 images. RF-DETR finds the vehicles in each
image ([scripts/README.md](../scripts/README.md#choosing-a-detection-model)), and gold averages them per camera per
hour.

Cameras see different amounts of road, and some are far from the road, so raw counts can't be compared between
cameras. We use three measures instead, all in `gold.camera_hourly`:

| Measure | What it is | Use it for |
|---|---|---|
| `traffic_index` | Vehicles, divided by the same camera's average before 19:00. 1.25 means 25% busier than usual for that camera | When a camera is busy |
| `vs_usual` | Vehicles, divided by the same camera's average at the same hour on every day | Comparing days, and hours after dark |
| `queued` | Vehicles in an image that have at least two others close by, where close means the centres are less than 1.6 times the vehicles' average size apart | Comparing places |

The average behind `traffic_index` covers every hour before 19:00, weekdays and weekends, wet or dry. The analysis
leaves out wet hours afterwards, so the index stays the same whichever hours a chart shows.

**How `queued` works.** Each box's size is the square root of its area, and its position is its centre. Two vehicles
are close when their centres are less than 1.6 times their average size apart, about one and a half vehicle
lengths. A vehicle counts as queued when at least two others are close to it, so a pair of cars side by side is
not a queue. `queued` is the average of these vehicles over the images in the hour.

From `queued` the dashboard and the analysis call a road **clear** under 6, **medium** from 6, and **crowded** from 15.
These lines are our own judgement, not a standard. In daytime hours without rain, they put 50% of camera-hours
in clear, 36% in medium and 13% in crowded. A crowded image can also be a queue at a red light, because one image
can't tell the two apart.

**Why `queued`, and where the lines come from.** We first judged 64 random images by eye as crowded or not, before
looking at any measure. `queued` told the crowded images from the rest with a score (AUC) of 98%, against 72% for
`traffic_index`, which shows when one camera is busy but not whether its road is full. The first lines, 3 and 8,
were set with the YOLO counts. RF-DETR finds more vehicles, so we moved them to 6 and 15, which split the hours
like the old ones did, and checked images near each line: 3–4 queued vehicles look clear, 12–13 medium and 16–17
crowded.

## What we leave out, and why

| Rule | Where | What it removes |
|---|---|---|
| [Unreadable images](#unreadable-images) | silver | 504 images |
| [Repeated pictures from stuck cameras](#repeated-pictures) | silver | 640 images |
| [One vehicle labelled as two types](#one-vehicle-labelled-twice) | silver | No boxes from RF-DETR |
| [Hours with fewer than 4 usable images](#hours-with-few-images) | gold | 625 of 10,728 camera-hours |
| [Hours after dark, from 19:00](#after-dark) | analysis, dashboard | 19:00–21:59 |
| [Hours with at least 1 mm of rain](#wet-hours) | analysis, dashboard | 524 of 8,714 daytime camera-hours (6%) |
| [Open-Meteo rainfall](#open-meteo-rainfall) | silver | The column |
| [Incidents that aren't accidents or breakdowns, and repeated reports](#incidents) | silver, gold | 301 of 600 reports in Bangkok |

### Unreadable images

**Rule:** images that are plain white are not counted. Their counts in `silver.observations` are empty,
not 0, because 0 would mean an empty road.

**Why:** the model finds no vehicles in a white image, which would look like an empty road.

**Evidence:** `scripts/eda/detect-image-quality.py` measures each image's brightness, contrast, sharpness and size,
and `clean-image-quality.py` marks the ones that are nearly one colour all over as `suspicious`. Silver leaves out
images that are marked `suspicious` or not `valid`. All 504 marked images are plain white:
each has a brightness of 255 and a contrast of 0, and is 400 × 266 pixels, a size no usable image has.

### Repeated pictures

**Rule:** when a camera sends exactly the same picture more than once, every copy is left out, including the first.

**Why:** a camera that stops updating keeps sending its last picture, often for hours, while the file names keep
the new times. Counting those copies would repeat one moment as many hours of traffic. The first copy is left out
too, because it can already be older than its file name says.

**Evidence:** `scripts/hash-images.py` hashes the pixels of every image, so the same picture saved as different
bytes still matches. 640 images are copies, mostly from five cameras: 150 (126 images), 938 (102), 206 (97),
939 (97) and 395 (79). Camera 150 sent one night picture all through Thursday daytime. A silver check fails if
an image with at least 3 vehicles has exactly the same boxes as another image from the same camera.

### One vehicle labelled twice

**Rule:** when two boxes in an image cover more than 70% of the same area, only the more confident one is kept.

**Why:** a detector can report one vehicle as both a car and a truck, which counts it twice.

**Evidence:** about 3% of YOLO26x boxes were such pairs. `detect-vehicles.py` already merges RF-DETR boxes that
overlap more than 50%, whatever their type, so the rule removes none of its 824,361 boxes. We keep it in case the model changes again.

### Hours with few images

**Rule:** a camera-hour needs at least 4 usable images, out of about 6.

**Why:** one image is one moment, at a red or a green light. An average of fewer images swings too much. A
missing row then means no data, not no traffic.

**Evidence:** 625 of 10,728 camera-hours are left out. 473 of them had 1–3 usable images, and the rest had none.
174 of them are on Thursday 27 August before 09:00, when few cameras sent images at all, and many are at 21:00, when
most cameras had already stopped for the day.

### After dark

**Rule:** the analysis and the dashboard use 06:00–18:59. Gold keeps every hour, and marks 19:00 onwards with `is_night`.

**Why:** in the dark and in headlight glare the model misses vehicles, so counts fall even when traffic doesn't.
Sunset in Bangkok in late August is around 18:30 ([timeanddate](https://www.timeanddate.com/sun/thailand/bangkok)),
so most of the 18:00 hour is still light.

**Evidence:** weekday hours without rain, all cameras:

| Hour | Vehicles per image | `traffic_index` | Share crowded |
|---|---|---|---|
| 16:00 | 16.4 | 1.19 | 20% |
| 17:00 | 17.6 | 1.26 | 26% |
| 18:00 | 15.0 | 1.06 | 20% |
| 19:00 | 11.4 | 0.79 | 8% |
| 20:00 | 9.3 | 0.63 | 4% |

18:00 still looks like the end of the evening rush, but from 19:00, after sunset, counts fall by a third within an
hour. We checked night images by eye: YOLOv8n clearly undercounted 7 of 10 images at 19:00, for example finding 8
vehicles in a traffic jam of more than 20. RF-DETR finds far more (11.1 vehicles per image after 18:00, against 2.4
for YOLOv8n), but still misses vehicles hidden by glare, so we can't tell how much of the fall is real.

### Wet hours

**Rule:** the analysis and the dashboard leave out a camera-hour when the nearest BMA rain station measured at
least 1 mm of rain in it. Gold keeps these hours, and marks them with `is_wet`. The traffic map still shows them,
with a drop that warns the count may be low.

**Why:** rain on the lens blurs the image, so the model may miss vehicles, and a rainy hour would look quieter.
Light drizzle barely changes the counts, so it stays in.

**Evidence:** weekday daytime hours, each compared with the same camera at the same hour on other days:

| Rain in the hour | `vs_usual` | Camera-hours |
|---|---|---|
| None | 1.07 | 5,909 |
| Under 1 mm | 0.98 | 176 |
| 1–5 mm | 1.03 | 28 |
| 5 mm or more | 0.94 | 21 |

Counts are a little lower in rain, and lowest in heavy rain, but the effect is small and the wet hours are few.
Images in rain are not blurrier by our sharpness measure either. So the evidence that rain hides vehicles is weak,
and the 1 mm line is our own choice: it removes the hours where an effect is most likely, and keeps 365 drizzly
camera-hours that the earlier rule (any rain) left out. Because of this, we don't use the data to say how rain
affects traffic.

The rule matters most at weekends: it removes 18% of weekend daytime camera-hours, against 0.8% on weekdays,
because it rained on both weekend afternoons. At 15:00, fewer than 75 cameras were dry on the weekend, so the
weekday-weekend comparison leaves that hour out.

### Open-Meteo rainfall

**Rule:** we use Open-Meteo for temperature, humidity and cloud cover, but not for rain.

**Why:** Open-Meteo rainfall is a model's estimate for a grid square, while BMA stations measure it.

**Evidence:** across the 160 hours, the average rain at the BMA stations and Open-Meteo's rain have a correlation of
only 0.19. In 15 hours Open-Meteo reported at least 1 mm while the stations averaged under 0.2 mm, and never the
other way round.

### Incidents

**Rule:** the analysis uses only accidents and breakdowns, and treats a report within 30 minutes and about 500 m of
an earlier one as a repeat. Next to each image, silver counts breakdowns, accidents, floods, fires and closed
roads within 500 m that lasted up to a day.

**How:**
- "In or around Bangkok" is a box from latitude 13.49 to 13.96 and longitude 100.32 to 100.94.
- An accident or breakdown is Longdo type 3 or 1 whose title starts with อุบัติเหตุ (accident) or รถเสีย (breakdown).
  The title check leaves out progress updates on an earlier report.
- A report is a repeat when an earlier one started up to 30 minutes before it and less than 0.0045 degrees away in
  both latitude and longitude, about 500 m.

**Why:** most Longdo reports near cameras are roadworks lasting months, which are part of a road's normal traffic.
People also report the same accident more than once.

**Evidence:**
- Of 5,464 images taken near an active report, only 332 were near a short incident of those types. The rest were near long roadworks.
- Of 600 reports in Bangkok, 313 are accidents or breakdowns, and 299 remain after removing repeats.
- 576 of the 600 reports end exactly 60 minutes after they start, which looks like Longdo's default rather than when the incident was cleared. We therefore use only the start time.

### Roads

**Rule:** each camera belongs to the nearest main road within 100 m. Main roads are the OSM classes motorway, trunk,
primary, secondary and tertiary. At 15 junctions, where the nearest road isn't the one the camera watches, we use
the road named in the camera's description instead. `silver.roads` also keeps unclassified and residential roads,
but leaves out paths, footways, service roads and the other OSM classes.

**Evidence:** cameras are a median of 3.0 m from their road, and at most 78.9 m. A silver check fails if a camera
has no road.

### Rain and weather for each camera

**Rule:** each camera takes its rain from the nearest BMA rain station, and its temperature, humidity and cloud cover
from the nearest Open-Meteo point. Rain is matched to the hour the image was taken in. The weather values are given
on the hour, so each image takes the nearest one. An hour with no rain reading would count as dry, but every
camera-hour has one.

**Evidence:** cameras are a median of 860 m from their rain station, and at most 3.1 km, with 5 cameras more than
2 km away. The Open-Meteo points are a median of 5.1 km away, at most 8.5 km.

## Checks that stop a bad build

`build-silver.py` and `build-gold.py` count problems after each build. If any count isn't 0, the build is rolled
back and the previous tables stay.

**Silver**
- Images without a camera
- Images without a quality result
- Duplicate images
- Images lost or repeated by joins
- Images whose counts and detections disagree
- Cameras without a road
- Repeated pictures counted as traffic

**Gold**
- Repeated camera hours
- Repeated city hours
- Cameras without a summary
- Hours without rainfall
- Hours without a traffic index
