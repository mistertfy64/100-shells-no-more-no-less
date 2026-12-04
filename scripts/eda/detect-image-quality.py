"""
Detects image quality
"""


from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import cv2
import numpy as np
import pandas as pd
from tqdm import tqdm

IMAGE_DIR = Path("images")
OUTPUT_FILE = "output/image_quality.csv"

def assess_image(path):
    path = Path(path)

    try:
        img = cv2.imread(str(path))

        if img is None:
            return {
                "filename": path.name,
                "valid": False
            }

        height, width = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Resize for faster and more consistent processing
        scale = min(1.0, 512 / max(height, width))
        if scale < 1:
            gray = cv2.resize(
                gray, None,
                fx=scale, fy=scale
            )

        # 1. Sharpness (Variance of Laplacian)
        sharpness = cv2.Laplacian(
            gray, cv2.CV_64F
        ).var()

        # 2. Brightness
        brightness = np.mean(gray)

        # 3. Exposure clipping
        dark_pixels = np.mean(gray <= 10) * 100
        bright_pixels = np.mean(gray >= 245) * 100

        # 4. Contrast
        contrast = np.std(gray)

        # 5. Entropy
        histogram = cv2.calcHist(
            [gray], [0], None, [256], [0, 256]
        ).flatten()

        probabilities = histogram / histogram.sum()
        probabilities = probabilities[probabilities > 0]

        entropy = -np.sum(
            probabilities * np.log2(probabilities)
        )

        # 6. Rough noise estimate
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        residual = gray.astype(np.float32) - blurred.astype(np.float32)
        noise_estimate = np.median(
            np.abs(residual - np.median(residual))
        ) * 1.4826

        return {
            "filename": path.name,
            "valid": True,
            "width": width,
            "height": height,
            "pixels": width * height,
            "sharpness": sharpness,
            "brightness": brightness,
            "dark_pixels_pct": dark_pixels,
            "bright_pixels_pct": bright_pixels,
            "contrast": contrast,
            "entropy": entropy,
            "noise_estimate": noise_estimate
        }

    except Exception as e:
        return {
            "filename": path.name,
            "valid": False,
            "error": str(e)
        }


def main():
    IMAGE_DIR = Path(
        "data/raw/initial/100_cameras/cctv_images"
    )

    OUTPUT_FILE = "output/image_quality.csv"

    # Find images recursively inside all camera directories
    paths = [
        p for p in IMAGE_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in {
            ".jpg", ".jpeg", ".png", ".bmp", ".webp"
        }
    ]

    print(f"Found {len(paths)} images.")

    with ProcessPoolExecutor() as executor:
        results = list(tqdm(
            executor.map(assess_image, paths),
            total=len(paths),
            desc="Assessing image quality"
        ))

    df = pd.DataFrame(results)

    # Extract camera ID from the parent directory
    df["camera_id"] = df["filename"].apply(
        lambda _: None
    )

    # More reliably derive camera ID from the original paths
    df["camera_id"] = [
        p.parent.name for p in paths
    ]

    # Put camera ID and filename first
    columns = ["camera_id"] + [
        col for col in df.columns if col != "camera_id"
    ]
    df = df[columns]

    df.to_csv(OUTPUT_FILE, index=False)

    print(f"\nSaved results to {OUTPUT_FILE}")
    print(f"Total images: {len(df)}")
    print(f"Successfully processed: {df['valid'].sum()}")
    print(f"Failed: {(~df['valid']).sum()}")

    print("\nSummary:")
    print(df.describe())

    camera_summary = df.groupby("camera_id").agg({
        "sharpness": "mean",
        "brightness": "mean",
        "contrast": "mean",
        "noise_estimate": "mean",
        "valid": "mean"
    })

    camera_summary.to_csv("output/camera_quality_summary.csv")

if __name__ == "__main__":
    main()
