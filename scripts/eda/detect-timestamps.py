import cv2
import easyocr
import re
import os
import pandas as pd

# Initialize OCR (English is sufficient for most CCTV timestamps)
reader = easyocr.Reader(['en'], gpu=False)

# Common timestamp patterns
TIMESTAMP_PATTERNS = [
    # YYYY-MM-DD HH:MM:SS
    r'\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(:\d{2})?',

    # DD-MM-YYYY HH:MM:SS
    r'\d{1,2}[-/]\d{1,2}[-/]\d{4}\s+\d{1,2}:\d{2}(:\d{2})?',

    # HH:MM:SS
    r'\b\d{1,2}:\d{2}:\d{2}\b',

    # HH:MM
    r'\b\d{1,2}:\d{2}\b',
]


def detect_timestamp(image_path):
    image = cv2.imread(image_path)

    if image is None:
        return {
            "has_timestamp": False,
            "detected_text": [],
            "error": "Unable to read image"
        }

    # Run OCR
    results = reader.readtext(image)

    detected_text = [result[1] for result in results]

    # Combine all detected text
    full_text = " ".join(detected_text)

    # Check for timestamp patterns
    for pattern in TIMESTAMP_PATTERNS:
        if re.search(pattern, full_text):
            return {
                "has_timestamp": True,
                "detected_text": detected_text,
                "error": None
            }

    return {
        "has_timestamp": False,
        "detected_text": detected_text,
        "error": None
    }


# Process all images in a directory
IMAGE_DIR = "./data/raw/1"  

results = []

for filename in os.listdir(IMAGE_DIR):
    if filename.lower().endswith(('.jpg', '.jpeg', '.png')):
        path = os.path.join(IMAGE_DIR, filename)

        detection = detect_timestamp(path)

        results.append({
            "filename": filename,
            "has_timestamp": detection["has_timestamp"],
            "detected_text": " | ".join(detection["detected_text"]),
            "error": detection["error"]
        })

        print(filename, detection["has_timestamp"])

# Export results
df = pd.DataFrame(results)
df.to_csv("timestamp_detection.csv", index=False)

print("\nResults saved to timestamp_detection.csv")
