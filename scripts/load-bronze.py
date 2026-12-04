# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==1.5.5", "pytz"]
# ///
"""
Loads the raw CSV files into the bronze tables of the DuckLake in lakehouse/

Run from the repository root. Files that are already loaded are skipped. A file
whose contents changed is loaded again, next to the rows of its earlier version.
"""

import hashlib
from pathlib import Path

import duckdb

SOURCES = {
    "camera_counts_raw": "yolo_new/counts.csv",
    "camera_detections_raw": "yolo_new/detections.csv",
    "camera_info_raw": "raw/cctv_info.csv",
    "image_quality_raw": "raw/image_quality_cleaned.csv",
    "image_hashes_raw": "raw/image_hashes.csv",
    "longdo_events_raw": "raw/longdo/events-*.full.csv",
    "osm_roads_raw": "raw/osm/roads.csv",
    "bma_rain_raw": "raw/bma_rain/bma-rain-*.csv",
    "open_meteo_hourly_raw": "raw/weather/open-meteo-*.csv",
}
TRACKING_COLUMNS = 4


def load(connection, table, path):
    with path.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    latest = connection.execute(
        f"SELECT file_sha256 FROM bronze.{table} WHERE source_file = ? ORDER BY ingested_at DESC LIMIT 1",
        [path.name],
    ).fetchone()
    if latest == (sha256,):
        print(f"{table}: skipped {path.name}, already loaded")
        return

    rows = connection.read_csv(path.as_posix(), header=True, all_varchar=True,
                               delimiter=",", quotechar='"', escapechar='"')
    header = [column.lstrip("﻿") for column in rows.columns]
    expected = connection.table(f"bronze.{table}").columns[:-TRACKING_COLUMNS]
    if header != expected:
        raise ValueError(f"{path} has columns {header}, but bronze.{table} expects {expected}")

    # Columns are matched by position
    inserted, = connection.execute(
        f"INSERT INTO bronze.{table} SELECT *, ?, row_number() OVER (), ?, now() FROM rows",
        [path.name, sha256],
    ).fetchone()
    print(f"{table}: loaded {inserted} rows from {path.name}")


def main():
    Path("lakehouse").mkdir(exist_ok=True)
    with duckdb.connect() as connection:
        connection.execute("INSTALL ducklake")
        connection.execute("ATTACH 'ducklake:lakehouse/catalog.ducklake' AS lake (DATA_PATH 'lakehouse/data/')")
        connection.execute("USE lake")
        connection.execute(Path("schemas/bronze.sql").read_text(encoding="utf-8"))
        for table, pattern in SOURCES.items():
            paths = sorted(Path("data").glob(pattern))
            if not paths:
                print(f"{table}: no file matches data/{pattern}")
            for path in paths:
                load(connection, table, path)


if __name__ == "__main__":
    main()
