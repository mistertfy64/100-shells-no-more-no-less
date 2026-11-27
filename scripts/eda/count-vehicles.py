"""
Counts number of cars in each image
"""

from ultralytics import YOLO
import matplotlib.pyplot as plt
import os
import re
import csv

def get_date_from_file_name(file_name: str):
    return re.search(r"(?<!\d)\d{8}(?!\d)", file_name)


def get_time_from_file_name(file_name: str):
    return re.search(r"(?<!\d)\d{6}(?!\d)", file_name)


def convert_time_to_seconds(number: int | str):
    number = int(number)
    h, remainder = divmod(number, 10000)
    m, s = divmod(remainder, 100)

    seconds = h * 3600 + m * 60 + s
    return seconds


data = {}

model = YOLO("yolov8n.pt")  # downloads automatically on first run
source_directory = input(
    "Enter source directory (e.g., data/raw/initial/100_cameras/cctv_images/11): "
)

files: list[str] = [
    file
    for file in os.listdir(source_directory)
    if os.path.isfile(os.path.join(source_directory, file))
]

totals: list[int] = []

for file in sorted(files):
    results = model.predict(
        os.path.join(source_directory, file),
        classes=[2, 3, 5, 7],
        verbose=False,
        save=False,
        show=False,
    )

    detections: dict[str, int] = {}
    for result in results:
        for box in result.boxes:
            class_id = int(box.cls[0])
            class_name = result.names[class_id]
            confidence = float(box.conf[0])
            coords = box.xyxy[0].tolist()

            if class_name not in detections:
                detections[class_name] = 0
            detections[class_name] += 1

    total = 0
    for detection in detections:
        total += detections[detection]

    date_match = get_date_from_file_name(file)
    time_in_day_match = get_time_from_file_name(file)
    if not date_match or not time_in_day_match:
        continue

    date = date_match.group(0)
    if date not in data:
        data[date] = {}
    seconds = convert_time_to_seconds(int(time_in_day_match.group(0)))
    data[date][seconds] = total

for day in data:
    times, amount = zip(*sorted(data[day].items()))
    plt.plot(times, amount, color="blue")
    plt.grid(True)

    # TODO: Change file name
    plt.savefig(f"output/{day}.png")
    plt.cla()

    with open(f"output/cars-{day}.csv", "w", newline="", encoding="utf-8") as file:
      writer = csv.writer(file)
      writer.writerow(["time", "cars"])
      writer.writerows(data[day].items())
