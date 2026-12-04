"""
Use this after `detect-image-quality.py`
"""

import pandas as pd

INPUT_CSV = "output/image_quality.csv"
OUTPUT_CSV = "output/image_quality_cleaned.csv"

df = pd.read_csv(INPUT_CSV)

# Detect completely white or black images
pure_white = (
    (df["brightness"] >= 254.9) &
    (df["contrast"] <= 0.1) &
    (df["sharpness"] <= 0.1)
)

pure_black = (
    (df["brightness"] <= 0.1) &
    (df["contrast"] <= 0.1) &
    (df["sharpness"] <= 0.1)
)

# Detect nearly uniform images
nearly_uniform = (
    (df["contrast"] <= 1.0) &
    (df["sharpness"] <= 1.0)
)

# Combine conditions
corrupted = pure_white | pure_black
suspicious = nearly_uniform

# Only change images previously marked as valid
corrupted &= df["valid"].eq(True)
suspicious &= df["valid"].eq(True)

# Add a new suspicious column
df["suspicious"] = False

# Mark them as invalid/suspicious
df.loc[corrupted, "valid"] = False
df.loc[suspicious, "suspicious"] = True
# Save results
# Save corrupted images separately
corrupted_df = df.loc[corrupted].copy()
corrupted_df.to_csv("output/corrupted_images.csv", index=False)

# Save cleaned dataset
df.to_csv(OUTPUT_CSV, index=False)

print(f"Corrupted images saved: {len(corrupted_df)}")

print(f"Detected invaild images: {corrupted.sum()}")
print(f"Detected suspicious images: {suspicious.sum()}")
print(f"Remaining valid images: {df['valid'].sum()}")

print("\nExamples:")
print(
    df.loc[corrupted, [
        "camera_id",
        "filename",
        "brightness",
        "contrast",
        "sharpness"
    ]].head(20)
)

print(f"\nSaved to {OUTPUT_CSV}")
