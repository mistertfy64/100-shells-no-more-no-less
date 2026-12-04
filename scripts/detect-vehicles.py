# /// script
# requires-python = ">=3.12"
# dependencies = ["ultralytics==8.4.226", "torch==2.8.0", "torchvision==0.23.0"]
#
# [[tool.uv.index]]
# name = "pytorch-cuda"
# url = "https://download.pytorch.org/whl/cu129"
# explicit = true
#
# [tool.uv.sources]
# torch = { index = "pytorch-cuda", marker = "sys_platform != 'darwin'" }
# torchvision = { index = "pytorch-cuda", marker = "sys_platform != 'darwin'" }
# ///
"""
Detects the vehicles in every camera image, and writes counts.csv and detections.csv

Run from the repository root. Each camera is saved when it finishes, so running
this again continues from the first unfinished camera. To start over, or to use
another model, choose a new --output-dir.
"""

import argparse
import csv
import re
import time
from pathlib import Path

import cv2
import numpy
from ultralytics import YOLO

VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
COUNT_COLUMNS = ["camera", "file", "date", "time", *VEHICLES.values(), "total"]
DETECTION_COLUMNS = ["camera", "file", "date", "time", "class_name", "confidence", "x1", "y1", "x2", "y2"]


def detect(model, path):
    """Return the count row and the detection rows of one image."""
    year, month, day, hour, minute, second = re.search(
        r"_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)$", path.stem).groups()
    key = [path.parent.name, path.name, f"{year}-{month}-{day}", f"{hour}:{minute}:{second}"]

    # OpenCV can't open paths with Thai text on Windows, so decode the bytes instead
    data = numpy.fromfile(path, numpy.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if image is None:
        print(f"Unreadable, counted as 0 vehicles: {path.name}", flush=True)
        return key + [0] * 5, []

    boxes = model.predict(image, imgsz=640, conf=0.25, classes=list(VEHICLES), verbose=False)[0].boxes
    names = [VEHICLES[int(number)] for number in boxes.cls]
    detections = [
        key + [name, round(confidence, 3), *(round(corner, 1) for corner in corners)]
        for name, confidence, corners in zip(names, boxes.conf.tolist(), boxes.xyxy.tolist())
    ]
    return key + [names.count(name) for name in VEHICLES.values()] + [len(names)], detections


def write_csv(path, rows):
    # Renamed once complete, so an interrupted run never leaves half a file
    partial = path.with_suffix(".partial")
    with partial.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)
    partial.replace(path)


def combine(paths, columns, output):
    with output.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerow(columns)
        for path in paths:
            with path.open(encoding="utf-8", newline="") as part:
                file.write(part.read())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, default=Path("data/raw/initial/100_cameras/cctv_images"),
                        help="folder with one subfolder of images per camera")
    parser.add_argument("--output-dir", type=Path, default=Path("data/yolo_new"))
    parser.add_argument("--model", default="yolo26x.pt")
    args = parser.parse_args()

    cameras = sorted((path for path in args.images.iterdir() if path.is_dir()), key=lambda path: int(path.name))
    parts = args.output_dir / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    count_parts = [parts / f"{camera.name}-counts.csv" for camera in cameras]
    detection_parts = [parts / f"{camera.name}-detections.csv" for camera in cameras]

    model = YOLO(args.model)
    for number, camera in enumerate(cameras):
        if count_parts[number].exists():
            continue
        start = time.time()
        results = [detect(model, path) for path in sorted(camera.glob("*.jpg"))]
        write_csv(detection_parts[number], [row for _, rows in results for row in rows])
        write_csv(count_parts[number], [row for row, _ in results])
        print(f"{number + 1}/{len(cameras)} camera {camera.name}: "
              f"{len(results)} images in {time.time() - start:.0f} s", flush=True)

    combine(count_parts, COUNT_COLUMNS, args.output_dir / "counts.csv")
    combine(detection_parts, DETECTION_COLUMNS, args.output_dir / "detections.csv")
    print(f"Saved counts.csv and detections.csv in {args.output_dir}")


if __name__ == "__main__":
    main()
