# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==1.5.5"]
# ///
"""
Rebuilds the gold tables in lakehouse/ from silver, and saves each as a CSV in data/gold/

Run from the repository root after build-silver.py. If a check fails, the
previous gold tables are kept.
"""

from pathlib import Path

import duckdb

TABLES = ["camera_hourly", "city_hourly", "camera_summary", "camera_roads", "incidents"]

# Each query counts problems, so it must return 0
CHECKS = {
    "repeated camera hours": "SELECT count(*) - count(DISTINCT (camera_id, hour_start)) FROM gold.camera_hourly",
    "repeated city hours": "SELECT count(*) - count(DISTINCT hour_start) FROM gold.city_hourly",
    "cameras without a summary": "SELECT count(*) FROM gold.camera_summary WHERE daytime_vehicles IS NULL OR weekend_change IS NULL",
    "hours without rainfall": "SELECT count(*) FROM gold.camera_hourly WHERE rain_mm IS NULL",
    "hours without a traffic index": "SELECT count(*) FROM gold.camera_hourly WHERE traffic_index IS NULL",
}


def main():
    output = Path("data/gold")
    output.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as connection:
        connection.execute("INSTALL ducklake; INSTALL spatial; LOAD spatial")
        connection.execute("ATTACH 'ducklake:lakehouse/catalog.ducklake' AS lake")
        connection.execute("USE lake")
        connection.execute("BEGIN")
        connection.execute(Path("schemas/gold.sql").read_text(encoding="utf-8"))
        for problem, query in CHECKS.items():
            count, = connection.execute(query).fetchone()
            if count:
                raise SystemExit(f"Gold was not updated: {count} {problem}")
        connection.execute("COMMIT")

        for table in TABLES:
            path = output / f"{table}.csv"
            rows, = connection.execute(
                f"COPY (FROM gold.{table} ORDER BY ALL) TO '{path.as_posix()}' (HEADER)").fetchone()
            print(f"{table}: {rows} rows, saved to {path.as_posix()}")


if __name__ == "__main__":
    main()
