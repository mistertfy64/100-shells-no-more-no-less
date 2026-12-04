import argparse
import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from camera_period import camera_period

ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
BANGKOK_TZ = "Asia/Bangkok"
BANGKOK_POINTS = [(lat, lon) for lat in (13.7, 13.8) for lon in (100.4, 100.5, 100.6)]
VARIABLES = ("rain", "precipitation", "temperature_2m", "relative_humidity_2m", "cloud_cover")


def point(value):
    try:
        lat, lon = map(float, value.split(","))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected a latitude,longitude pair")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=date.fromisoformat, help="Defaults to the camera period")
    parser.add_argument("--end-date", type=date.fromisoformat, help="Defaults to the camera period")
    parser.add_argument("--point", type=point, action="append", help="Override the default points; repeat for more")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/weather"))
    args = parser.parse_args()
    if args.start_date and args.end_date:
        first = datetime.combine(args.start_date, datetime.min.time())
        last = datetime.combine(args.end_date, datetime.max.time())
    elif args.start_date or args.end_date:
        parser.error("Give both --start-date and --end-date, or neither")
    else:
        first, last = (datetime.fromisoformat(time).replace(minute=0, second=0) for time in camera_period())
        last += timedelta(hours=1)  # Rainfall covers the preceding hour
        args.start_date, args.end_date = first.date(), last.date()
    if args.start_date > args.end_date:
        parser.error("--start-date must be on or before --end-date")

    points = args.point or BANGKOK_POINTS
    parameters = {
        "latitude": ",".join(str(lat) for lat, _ in points),
        "longitude": ",".join(str(lon) for _, lon in points),
        "start_date": args.start_date.isoformat(),
        "end_date": args.end_date.isoformat(),
        "timezone": BANGKOK_TZ,
        "hourly": ",".join(VARIABLES),
        "models": "best_match",
    }
    url = ENDPOINT + "?" + urlencode(parameters)
    request = Request(url, headers={"User-Agent": "BangkokTrafficDSDE/0.1"})
    with urlopen(request, timeout=40) as response:
        raw = response.read()
    payload = json.loads(raw)
    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(points):
        raise ValueError("Open-Meteo returned an unexpected number of locations")

    expected_hours = (args.end_date - args.start_date).days * 24 + 24
    first_hour = datetime.combine(args.start_date, datetime.min.time())
    expected_times = [
        (first_hour + timedelta(hours=hour)).isoformat(timespec="minutes")
        for hour in range(expected_hours)
    ]
    rows = []
    for location_id, ((lat, lon), location) in enumerate(zip(points, locations, strict=True), 1):
        hourly = location["hourly"]
        if location["utc_offset_seconds"] != 25_200 or hourly["time"] != expected_times:
            raise ValueError(f"Unexpected hourly coverage or UTC offset at location {location_id}")
        for timestamp, *values in zip(hourly["time"], *(hourly[key] for key in VARIABLES), strict=True):
            if first <= datetime.fromisoformat(timestamp) <= last:
                rows.append([location_id, lat, lon, location["latitude"], location["longitude"],
                             timestamp + "+07:00", *values])

    args.raw_dir.mkdir(parents=True, exist_ok=True)
    stem = f"open-meteo-{args.start_date}_{args.end_date}"
    (args.raw_dir / f"{stem}.response.json").write_bytes(raw)
    metadata = {
        "source_url": url,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_model": parameters["models"],
        "timezone": BANGKOK_TZ,
        "rows": len(rows),
    }
    (args.raw_dir / f"{stem}.metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    csv_path = args.raw_dir / f"{stem}.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["location_id", "requested_latitude", "requested_longitude",
                         "grid_latitude", "grid_longitude", "time_bangkok",
                         "rain_mm", "precipitation_mm", "temperature_c",
                         "relative_humidity_pct", "cloud_cover_pct"])
        writer.writerows(rows)
    print(f"Saved {len(rows)} hourly rows across {len(points)} locations to {csv_path}")


if __name__ == "__main__":
    main()
