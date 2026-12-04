import csv
from pathlib import Path

CAMERA_FILES = (Path("data/yolo_new/counts.csv"), Path("data/yolo_new/detections.csv"))


def camera_period():
    """Return the first and last camera timestamps, as YYYY-MM-DD HH:MM:SS."""
    times = set()
    for path in CAMERA_FILES:
        with path.open(encoding="utf-8-sig", newline="") as file:
            times.update(f"{row['date']} {row['time']}" for row in csv.DictReader(file))
    return min(times), max(times)
