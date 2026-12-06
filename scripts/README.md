# Scripts

The pipeline, in the order `run-pipeline.py` runs it. Run every script from the repository root.

| Script | What it does |
|---|---|
| `run-pipeline.py` | Prefect flow that runs the steps below in order, and the scrapers when their files are missing |
| `detect-vehicles.py` | Finds cars, motorcycles, buses and trucks in every image with RF-DETR Large ([below](#vehicle-detection)) |
| `hash-images.py` | Hashes each image's pixels, to find repeated pictures from stuck cameras |
| `load-bronze.py`, `build-silver.py`, `build-gold.py` | Build the lakehouse layers. [schemas/README.md](../schemas/README.md) describes them |
| `analyze.py` | The analyses ([below](#how-each-analysis-works)), saved as tables and charts in `data/analysis/` |

## Vehicle detection

`detect-vehicles.py` turns the CCTV images into `data/rfdetr/counts.csv` and `data/rfdetr/detections.csv`, and
`hash-images.py` turns them into `data/raw/image_hashes.csv`. The images themselves are not in `data.zip`. To run
these again, pass the image folder to the pipeline with `--images`. Detection needs an NVIDIA GPU and takes over an
hour.

The model keeps boxes with a confidence of at least 0.25, and when two boxes overlap more than 50%, whatever their
type, it keeps only the more confident one (NMS). Each camera is saved when it finishes, so an interrupted run
continues from the first unfinished camera.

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
[What we leave out](../schemas/README.md#what-we-leave-out-and-why) explains. We use the counts for trends rather than exact numbers,
so we didn't measure accuracy on more images.

## How each analysis works

`scripts/analyze.py` uses daytime hours (06:00–18:59) with under 1 mm of rain.

- **Bottlenecks.** For each camera, the share of weekday hours that are crowded, and the same share at 11:00–14:59. A place counts as a bottleneck when it is crowded in at least half of the hours.
- **Places busier at weekends.** For each camera, average vehicles at 11:00–14:59 on the weekend, divided by the same on weekdays. Midday is used because it rained on both weekend afternoons. Each camera is only compared with itself, and a place is shown when it has at least 10% more, because with two weekend days a smaller difference can be chance.
- **Trucks.** All trucks found on weekdays in each hour, divided by all vehicles in that hour. The model sometimes labels pickups and SUVs as trucks. That error would be similar at every hour, so it can't explain why the share doubles at midday.
- **Weekday and weekend.** The average `traffic_index` of each hour, first per camera and then across cameras. An hour is left out when fewer than 75 cameras have data on both.
- **Camera groups.** K-means on each camera's weekday day: its average vehicles in each hour from 06:00 to 18:00,
  divided by its own average over those hours, so the groups follow when a camera is busy, not how many vehicles
  it sees. K-means runs 50 times from different starts with a fixed seed (`n_init=50`, `random_state=0`), so it
  gives the same groups every time. To test how stable the groups are, the weekdays are split into two sets of
  alternate days (25, 27, 31 and 26, 28 August), the cameras are grouped on one set, and we count how many land in
  the same group on the other. The group whose average is highest at 07:00 is named the busy morning, the group
  of the other two that is highest at 17:00 the busy evening, and the last one steady all day. We compared 2 to 6 groups, using how well the groups separate (silhouette) and how often a camera lands in the same group when the days are split in two. With 3 groups, the scores are 0.21 and 79%. 4 groups separate slightly better (0.22), but a camera lands in the same group less often (77%), so we use 3. The groups are a busy morning (37 cameras), a busy evening (13) and steady all day (50).
- **Incidents and traffic.** Weekday accidents and breakdowns by hour, next to `traffic_index`. They don't rise and fall together, so we draw no conclusion from it.

### Analysis results

`scripts/analyze.py` reads gold, and saves a CSV and a chart in `data/analysis/` for each analysis.
[How each analysis works](#how-each-analysis-works) explains how each one is calculated.

| File | What it holds |
|---|---|
| `bottlenecks` | For each camera, the share of weekday hours that are crowded, overall and at 11:00–14:59 |
| `weekend_places` | For each camera, vehicles at 11:00–14:59 on weekdays and at weekends |
| `trucks` | Share of vehicles that are trucks in each weekday hour |
| `weekday_weekend` | `traffic_index` in each hour on weekdays and at weekends |
| `camera_groups`, `camera_group_hours`, `group_count_choices` | The K-means groups, their average day, and the scores for 2 to 6 groups |
| `incidents` | Weekday accidents and breakdowns in each hour, next to `traffic_index` |

## Early experiments

`eda/` and `setup/` hold the experiments from before the pipeline. The pipeline doesn't run them, but
`eda/detect-image-quality.py` and `eda/clean-image-quality.py` made `data/raw/image_quality_cleaned.csv`, which
silver uses to leave out unreadable images.

| Script | What it does |
|---|---|
| `setup/1/main.py`, `setup/2/main.py` (run by `setup.sh`) | Take one image from each camera, and check whether each shows a timestamp in the picture |
| `eda/detect-timestamps.py` | Reads the timestamp printed in each image with OCR |
| `eda/detect-image-quality.py` | Measures each image's brightness, contrast, sharpness and size |
| `eda/clean-image-quality.py` | Marks white, black and nearly uniform images as unusable |
| `eda/detect-vehicles-yolo.py`, `eda/count-vehicles.py` | The YOLO counts that RF-DETR replaced |

**Why we don't use the timestamp in the image.** A camera that stops updating keeps sending the same picture under
new file names, so the time printed in the picture stays the same while the file name moves on. We first read that
time with OCR to find such cameras. Instead we compare the pixels of every image (`hash-images.py`): it finds every
repeated picture exactly, also on cameras that print no time, and can't misread a digit. So each image's time comes
from its file name, and the repeated pictures are left out in silver.
