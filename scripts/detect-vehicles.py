# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["rfdetr==1.13.0", "torch==2.8.0", "torchvision==0.23.0"]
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
this again continues from the first unfinished camera. To start over, choose a
new --output-dir.
"""

import argparse
import csv
import re
import time
from pathlib import Path

import torch
from PIL import Image
from rfdetr import RFDETRLarge
from torchvision.ops import nms

VEHICLES = {3: "car", 4: "motorcycle", 6: "bus", 8: "truck"}
# The lowest confidence that counts as a vehicle. Higher values miss many distant vehicles.
CONFIDENCE = 0.25
# Two boxes that overlap more than this are the same vehicle
OVERLAP = 0.5
COUNT_COLUMNS = ["camera", "file", "date", "time", *VEHICLES.values(), "total"]
DETECTION_COLUMNS = ["camera", "file", "date", "time", "class_name", "confidence", "x1", "y1", "x2", "y2"]


def detect(model, path):
    """Return the count row and the detection rows of one image."""
    year, month, day, hour, minute, second = re.search(
        r"_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)$", path.stem).groups()
    key = [path.parent.name, path.name, f"{year}-{month}-{day}", f"{hour}:{minute}:{second}"]

    try:
        image = Image.open(path).convert("RGB")
    except OSError:
        print(f"Unreadable, counted as 0 vehicles: {path.name}", flush=True)
        return key + [0] * 5, []

    found = model.predict(image, threshold=CONFIDENCE)
    found = found[[int(number) in VEHICLES for number in found.class_id]]
    found = found[nms(torch.tensor(found.xyxy), torch.tensor(found.confidence), OVERLAP).numpy()]
    names = [VEHICLES[int(number)] for number in found.class_id]
    detections = [
        key + [name, round(confidence, 3), *(round(corner, 1) for corner in corners)]
        for name, confidence, corners in zip(names, found.confidence.tolist(), found.xyxy.tolist())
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
    parser.add_argument("--output-dir", type=Path, default=Path("data/rfdetr"))
    args = parser.parse_args()

    cameras = sorted((path for path in args.images.iterdir() if path.is_dir()), key=lambda path: int(path.name))
    parts = args.output_dir / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    count_parts = [parts / f"{camera.name}-counts.csv" for camera in cameras]
    detection_parts = [parts / f"{camera.name}-detections.csv" for camera in cameras]

    model = RFDETRLarge()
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
