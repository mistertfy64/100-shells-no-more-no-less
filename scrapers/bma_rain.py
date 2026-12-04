# /// script
# requires-python = ">=3.12"
# dependencies = ["pymupdf"]
# ///
"""
Downloads hourly rainfall measured at Bangkok's rain stations, for the camera period

The Drainage Department publishes one PDF report per day, with a row per station
and a column per hour. A blank cell means no rain or no reading, and is saved as 0.
"""

import csv
import re
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pymupdf

from camera_period import camera_period

SITE = "https://weather.bangkok.go.th/rain/"
OUTPUT = Path("data/raw/bma_rain")


def download(path, **parameters):
    request = Request(f"{SITE}{path}?{urlencode(parameters)}", headers={"User-Agent": "BangkokTrafficDSDE/0.1"})
    with urlopen(request, timeout=120) as response:
        return response.read()


def get_stations():
    """Names and locations, from the map on the front page"""
    page = download("").decode("utf-8")
    pattern = r'"rain_code":"([^"]+)"[^{}]*?"rain_shortname_en":"([^"]*)","latitude":([\d.]+),"longitude":([\d.]+)'
    return {code: (name.strip(), latitude, longitude) for code, name, latitude, longitude in re.findall(pattern, page)}


def get_report(date):
    return download(
        "RPT/frmReport.aspx", rain_id=0, rain_type=1, rain_type_station=0, radio=1, language="en",
        datePick_start_day=f"{date:%d/%m/%Y}", datePick_start_month=date.year,
        datePick_start_year=date.year, datePick_stop_year=date.year,
    )


def read_report(pdf):
    """Yields each station's name, cut short to fit its column, and its rainfall in each of the 24 hours"""
    for page in pymupdf.open(stream=pdf):
        words = [(word[4], (word[0] + word[2]) / 2, word[1]) for word in page.get_text("words")]
        headings = [(int(text), x) for text, x, y in words if re.fullmatch(r"[0-2]\d", text) and 90 < y < 105]
        if len(headings) != 24:
            continue  # The first pages only have charts
        # A station's name is always at the top of its row
        names = {}
        for text, x, y in sorted(words, key=lambda word: word[1]):
            if x < 144 and 105 < y < 535:
                names.setdefault(round(y), []).append(text)
        for top, name in names.items():
            if name == ["Maximum"]:
                continue  # Summary of all stations, at the end of the table
            rain, total = [0.0] * 24, 0.0
            for text, x, y in words:
                if top - 2 < y < top + 10 and re.fullmatch(r"\d+\.\d\d", text):
                    if x < 720:
                        hour = min(headings, key=lambda heading: abs(heading[1] + 4 - x))[0]
                        rain[hour] = float(text)
                    elif x < 775:
                        total = float(text)
            if abs(sum(rain) - total) > 0.01:
                raise ValueError(f"{name} has {sum(rain)} mm by hour, but the report says {total} mm")
            yield " ".join(name), rain


def main():
    stations = get_stations()
    first, last = (datetime.fromisoformat(value).replace(minute=0, second=0) for value in camera_period())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows, unplaced = [], set()
    date = first.replace(hour=0)
    while date <= last:
        pdf = get_report(date)
        (OUTPUT / f"bma-rain-{date:%Y-%m-%d}.pdf").write_bytes(pdf)
        report = list(read_report(pdf))
        times_listed = Counter(name for name, _ in report)
        for name, rain in report:
            matches = [code for code, station in stations.items() if station[0].startswith(name)]
            if len(matches) != 1 or times_listed[name] > 1:
                unplaced.add(name)
                continue
            for hour, amount in enumerate(rain):
                start = date + timedelta(hours=hour)
                if first <= start <= last:
                    rows.append([matches[0], *stations[matches[0]], start.isoformat(sep=" "), amount])
        print(f"{date:%Y-%m-%d}: done")
        date += timedelta(days=1)
        time.sleep(1)

    path = OUTPUT / f"bma-rain-{first:%Y-%m-%d}_{last:%Y-%m-%d}.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["station_code", "station_name", "latitude", "longitude", "hour_start", "rain_mm"])
        writer.writerows(sorted(rows))
    print(f"Saved {len(rows)} hourly rows from {len({row[0] for row in rows})} stations to {path.as_posix()}")
    print(f"Left out {len(unplaced)} names that match no station or several: {sorted(unplaced)}")


if __name__ == "__main__":
    main()
