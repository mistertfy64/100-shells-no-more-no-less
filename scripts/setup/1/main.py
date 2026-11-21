"""
Gets one image from each directory in `data/raw/initial/100_cameras` and
places it in a new directory, with the file name being the name of the
original directory where it came from.
"""

import os
import shutil

source_directory: str = "data/raw/initial/100_cameras/cctv_images"
destination_directory: str = "data/raw/1"
source_directory_names: list[str] = [
    entry.name for entry in os.scandir(source_directory) if entry.is_dir()
]
os.makedirs(destination_directory, exist_ok=True)

for directory in source_directory_names:
    # sort files by name and then pick the first one for consistent behaviors
    # across different machines
    files: list[str] = sorted(
        [
            file
            for file in os.listdir(os.path.join(source_directory, directory))
            if os.path.isfile(os.path.join(source_directory, directory, file))
        ]
    )

    target: str = files[0]
    target_name, target_extension = os.path.splitext(target)

    source_file: str = os.path.join(source_directory, directory, target)
    destination_file: str = os.path.join(
        destination_directory, f"{directory}{target_extension}"
    )

    shutil.copy2(source_file, destination_file)

print("setup script 1 finished")
