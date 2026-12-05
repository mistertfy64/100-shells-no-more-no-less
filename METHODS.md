# Methods

How we count vehicles, turn the counts into traffic measures, what we leave out and why, and how each analysis
works. [DATA.md](DATA.md) describes the data and tables themselves.
Every number here comes from the lakehouse or `data/` built by the pipeline. To check one, rebuild with
`uv run scripts/run-pipeline.py` and query the tables named next to it.

## Choosing a detection model

We counted vehicles with three models in turn. Each one fixed problems we found in the one before.
`data/yolo_old/counts.csv`, `data/yolo_new/counts.csv` and `data/rfdetr/counts.csv` hold their results.

### YOLOv8n

The first counts came from YOLOv8n, the smallest YOLOv8 model. When we checked 20 images by eye,
from 10 cameras at 17:00 and 19:00, it clearly undercounted 7 of the 10 night images. At one camera
it found 8 vehicles in a traffic jam of more than 20, and at another it missed a bus. In daytime it
missed motorcycles waiting at lights, and it often labelled cars and taxis as buses.

### YOLO26x

YOLO26x, the largest YOLO26 model, found more vehicles in the same 20 images: 79% more at night
and 2.6 times as many motorcycles. It still missed distant vehicles in traffic jams, motorcycles
close together, and vehicles hidden by headlight glare.

### RF-DETR Large

We then tried RF-DETR Large, a transformer-based detector. To compare it with YOLO26x, we labelled
the vehicles in 40 images, day and night, by hand. We tuned each model's settings on 20 of them and
measured on the other 20:

| Model and settings | Boxes that are vehicles (precision) | Vehicles found (recall) | F1 |
|---|---|---|---|
| YOLO26x, confidence 0.25 | 98% | 51% | 0.67 |
| YOLO26x, confidence 0.1 | 91% | 67% | 0.77 |
| RF-DETR Large, confidence 0.5 | 100% | 50% | 0.67 |
| **RF-DETR Large, confidence 0.25, NMS 0.5** | **97%** | **82%** | **0.89** |

The labels started from the boxes both models found, which favours RF-DETR, and some distant
vehicles were left out. Counting every unclear box as wrong, RF-DETR still scores 0.84 and YOLO26x 0.66.

### Across all 61,319 images

| | YOLOv8n | YOLO26x | RF-DETR Large |
|---|---|---|---|
| Vehicles found | 266,140 | 518,623 | 834,070 |
| Per image, 06:00–17:59 | 4.9 | 9.1 | 14.3 |
| Per image, from 18:00 | 2.4 | 6.2 | 11.1 |
| Images with no vehicle | 17.0% | 4.6% | 2.3% |
| Cars | 202,734 | 382,376 | 570,961 |
| Motorcycles | 11,384 | 70,450 | 187,330 |
| Buses | 28,675 | 15,177 | 13,646 |
| Trucks | 23,347 | 50,620 | 62,133 |

YOLOv8n found more buses than the other two because it labelled many cars and taxis as buses.

We chose RF-DETR Large because it finds the most vehicles while nearly all of its boxes are vehicles.
Its counts are still low after dark, and may be through a wet lens, so the analysis leaves out those hours, as
[What we leave out](#what-we-leave-out-and-why) explains. We use the counts for trends rather than exact numbers,
so we didn't measure accuracy on more images.

## Measuring traffic

Each camera takes one image every 10 minutes, so an hour has about 6 images. RF-DETR finds the vehicles in each
image ([above](#choosing-a-detection-model)), and gold averages them per camera per hour.

Cameras see different amounts of road, and some are far from the road, so raw counts can't be compared between
cameras. We use three measures instead, all in `gold.camera_hourly`:

| Measure | What it is | Use it for |
|---|---|---|
| `traffic_index` | Vehicles, divided by the same camera's average before 19:00. 1.25 means 25% busier than usual for that camera | When a camera is busy |
| `vs_usual` | Vehicles, divided by the same camera's average at the same hour on every day | Comparing days, and hours after dark |
| `queued` | Vehicles in an image that have at least two others close by, where close means the centres are less than 1.6 times the vehicles' average size apart | Comparing places |

From `queued` the dashboard and the analysis call a road **clear** under 6, **medium** from 6, and **crowded** from 15.
These lines are our own judgement, not a standard. In daytime hours without rain, they put 50% of camera-hours
in clear, 36% in medium and 13% in crowded. A crowded image can also be a queue at a red light, because one image
can't tell the two apart.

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

**Rule:** images that are blank, cut off or broken are not counted. Their counts in `silver.observations` are empty,
not 0, because 0 would mean an empty road.

**Why:** the model finds no vehicles in a white or black image, which would look like an empty road.

**Evidence:** `scripts/eda/detect-image-quality.py` measures each image's brightness, contrast, sharpness and size,
and `clean-image-quality.py` marks the ones that can't be used. The marked images we opened were plain white.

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

**Why:** most Longdo reports near cameras are roadworks lasting months, which are part of a road's normal traffic.
People also report the same accident more than once.

**Evidence:**
- Of 5,464 images taken near an active report, only 332 were near a short incident of those types. The rest were near long roadworks.
- Of 600 reports in Bangkok, 313 are accidents or breakdowns, and 299 remain after removing repeats.
- 576 of the 600 reports end exactly 60 minutes after they start, which looks like Longdo's default rather than when the incident was cleared. We therefore use only the start time.

### Roads

**Rule:** each camera belongs to the nearest main road within 100 m. At 15 junctions, where the nearest road isn't
the one the camera watches, we use the road named in the camera's description instead.

**Evidence:** cameras are a median of 3.0 m from their road, and at most 78.9 m. A silver check fails if a camera
has no road.

## How each analysis works

`scripts/analyze.py` uses daytime hours (06:00–18:59) with under 1 mm of rain.

- **Bottlenecks.** For each camera, the share of weekday hours that are crowded, and the same share at 11:00–14:59. A place counts as a bottleneck when it is crowded in at least half of the hours.
- **Places busier at weekends.** For each camera, average vehicles at 11:00–14:59 on the weekend, divided by the same on weekdays. Midday is used because it rained on both weekend afternoons. Each camera is only compared with itself, and a place is shown when it has at least 10% more, because with two weekend days a smaller difference can be chance.
- **Trucks.** All trucks found on weekdays in each hour, divided by all vehicles in that hour. The model sometimes labels pickups and SUVs as trucks. That error would be similar at every hour, so it can't explain why the share doubles at midday.
- **Weekday and weekend.** The average `traffic_index` of each hour, first per camera and then across cameras. An hour is left out when fewer than 75 cameras have data on both.
- **Camera groups.** K-means on each camera's weekday `traffic_index` by hour. We compared 2 to 6 groups, using how well the groups separate (silhouette) and how often a camera lands in the same group when the days are split in two. With 3 groups, the scores are 0.21 and 79%. The groups are a busy morning (37 cameras), a busy evening (13) and steady all day (50).
- **Incidents and traffic.** Weekday accidents and breakdowns by hour, next to `traffic_index`. They don't rise and fall together, so we draw no conclusion from it.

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
