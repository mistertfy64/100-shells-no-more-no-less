# /// script
# requires-python = ">=3.12"
# dependencies = ["prefect>=3", "opentelemetry-api<1.46"]
# ///
"""
Runs every step, from collecting the data to the analysis

Data that is already in data/raw/ isn't downloaded again, unless you add --refresh.
Add --images with the folder of CCTV images to detect the vehicles again too.

Run from the repository root.
"""

import argparse
import os
import subprocess
from pathlib import Path

from prefect import flow, task

# Each scraper, and the file it saves in data/raw/
SCRAPERS = {
    "longdo.py --full": "longdo/events-*.full.csv",
    "osm.py": "osm/roads.csv",
    "open_meteo.py": "weather/open-meteo-*.csv",
    "bma_rain.py": "bma_rain/bma-rain-*.csv",
}


def run(script, *arguments):
    """Runs a script with its own dependencies, and shows its output in Prefect"""
    process = subprocess.Popen(
        ["uv", "run", "--no-project", script, *arguments],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
    )
    for line in process.stdout:
        # A progress bar rewrites its line, so only show how it ended
        print(line.decode(errors="replace").rstrip().split(chr(13))[-1])
    if process.wait():
        raise RuntimeError(f"{script} failed")


@task(task_run_name="{script}", log_prints=True)
def step(script, *arguments):
    run(script, *arguments)


@task(task_run_name="scrape {command}", log_prints=True, retries=2, retry_delay_seconds=30)
def scrape(command, refresh):
    if not refresh and any(Path("data/raw").glob(SCRAPERS[command])):
        print("Already downloaded")
        return
    script, *arguments = command.split()
    run(f"scrapers/{script}", *arguments)


@flow(name="bangkok-traffic", log_prints=True)
def pipeline(images=None, refresh=False):
    if images:
        step("scripts/detect-vehicles.py", "--images", images)
        step("scripts/hash-images.py", "--images", images)
    # The scrapers only collect the dates in the vehicle counts, so they come second
    for download in [scrape.submit(command, refresh) for command in SCRAPERS]:
        download.result()
    step("scripts/load-bronze.py")
    step("scripts/build-silver.py")
    step("scripts/build-gold.py")
    step("scripts/analyze.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", help="folder of CCTV images")
    parser.add_argument("--refresh", action="store_true", help="download the external data again")
    arguments = parser.parse_args()
    pipeline(arguments.images, arguments.refresh)
