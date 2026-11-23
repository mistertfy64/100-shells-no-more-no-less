"""
Counts number of cars in each image
"""
from ultralytics import YOLO 
import os

model = YOLO("yolov8n.pt")  # downloads automatically on first run
source_directory = input("Enter source directory (e.g., data/raw/initial/100_cameras/cctv_images/11): ")

files: list[str] = [
    file for file in os.listdir(source_directory) 
    if os.path.isfile(os.path.join(source_directory, file))
]

for file in sorted(files):
    results = model.predict(os.path.join(source_directory,file), classes=[2,3,5,7], 
        verbose=False,
        save=False,
        show=False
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


    print(f"{file}: ",end="")
    
    for detection in detections:
      print(f"{detections[detection]} {detection}(s)", end="")
    print("\n")
