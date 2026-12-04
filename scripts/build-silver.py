# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==1.5.5"]
# ///
"""
Rebuilds the silver tables in lakehouse/ from bronze

Run from the repository root after load-bronze.py. If a check fails, the
previous silver tables are kept.
"""

from pathlib import Path

import duckdb

# Each query counts problems, so it must return 0
CHECKS = {
    "images without a camera": "SELECT count(*) FROM silver.observations ANTI JOIN silver.cameras USING (camera_id)",
    "images without a quality result": "SELECT count(*) FROM silver.observations WHERE is_valid IS NULL",
    "duplicate images": "SELECT count(*) - count(DISTINCT image_file) FROM silver.observations",
    "images lost or repeated by joins": """
        SELECT abs((SELECT count(*) FROM silver.observations) - (SELECT count(*) FROM silver.observations_joined))""",
    "images whose counts and detections disagree": """
        SELECT count(*)
        FROM (FROM bronze.camera_counts_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
        LEFT JOIN (
            SELECT file, count(*) AS detected
            FROM (FROM bronze.camera_detections_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
            GROUP BY file
        ) USING (file)
        WHERE total::INTEGER != coalesce(detected, 0)""",
    "cameras without a road": "SELECT count(*) FROM silver.cameras WHERE road_id IS NULL",
    "repeated pictures counted as traffic": """
        SELECT count(*) - count(DISTINCT (camera_id, boxes)) FROM (
            SELECT camera_id, list((x1, y1, x2, y2) ORDER BY x1, y1, x2, y2) AS boxes
            FROM silver.detections GROUP BY camera_id, image_file HAVING count(*) >= 3)""",
}


def main():
    with duckdb.connect() as connection:
        connection.execute("INSTALL ducklake; INSTALL spatial; LOAD spatial")
        connection.execute("ATTACH 'ducklake:lakehouse/catalog.ducklake' AS lake")
        connection.execute("USE lake")
        connection.execute("BEGIN")
        connection.execute(Path("schemas/silver.sql").read_text(encoding="utf-8"))
        for problem, query in CHECKS.items():
            count, = connection.execute(query).fetchone()
            if count:
                raise SystemExit(f"Silver was not updated: {count} {problem}")
        connection.execute("COMMIT")

        tables = connection.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_catalog = 'lake' AND table_schema = 'silver' ORDER BY table_name""").fetchall()
        for table, in tables:
            rows, = connection.execute(f"SELECT count(*) FROM silver.{table}").fetchone()
            print(f"{table}: {rows} rows")
        road, weather, incident = connection.execute("""
            SELECT avg(has_road::INTEGER), avg(has_weather::INTEGER), avg((active_incidents > 0)::INTEGER)
            FROM silver.observations_joined""").fetchone()
        print(f"Images matched to a road: {road:.1%}, weather: {weather:.1%}, an active incident: {incident:.1%}")


if __name__ == "__main__":
    main()
