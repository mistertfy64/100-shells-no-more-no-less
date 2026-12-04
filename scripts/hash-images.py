# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow==12.0.0"]
# ///
"""
Hashes the pixels of every camera image, and writes image_hashes.csv

A camera that stops updating keeps sending the same picture, so silver uses the
hashes to find those images. Files are not compared directly, because the same
picture can be saved as different bytes. Run from the repository root.
"""

import argparse
import csv
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = True


def hash_pixels(path):
    with Image.open(path) as image:
        return path.parent.name, path.name, hashlib.md5(image.convert("RGB").tobytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, default=Path("data/raw/initial/100_cameras/cctv_images"),
                        help="folder with one subfolder of images per camera")
    parser.add_argument("--output", type=Path, default=Path("data/raw/image_hashes.csv"))
    args = parser.parse_args()

    paths = sorted(args.images.glob("*/*.jpg"))
    with ThreadPoolExecutor() as executor:
        rows = list(executor.map(hash_pixels, paths))
    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["camera_id", "filename", "pixels_md5"])
        writer.writerows(rows)
    print(f"Saved {len(rows)} hashes in {args.output}")


if __name__ == "__main__":
    main()
