"""
In the new folder from `scripts/setup/1/main.py`, see if every image has a timestamp IN THE IMAGE
(not part of a file name)
"""
import easyocr
import os

source_directory: str = "data/raw/1"

reader: easyocr.Reader = easyocr.Reader(["en"])

files: list[str] = [
    file for file in os.listdir(source_directory) 
    if os.path.isfile(os.path.join(source_directory, file))
]

for file in files:
    result = reader.readtext(os.path.join(source_directory, file))
    # print(file, result)

print("setup script 2 complete")
