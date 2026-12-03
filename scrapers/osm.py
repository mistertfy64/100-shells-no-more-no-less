import argparse
import csv
import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://ovp.dresel.systems/api-as/interpreter"
BANGKOK_RELATION = 92277
ROAD_TAGS = (
    "highway", "name", "name:en", "ref", "lanes", "lanes:forward",
    "lanes:backward", "oneway", "maxspeed", "surface", "bridge", "tunnel", "layer",
)


def fetch(query, endpoint):
    request = Request(
        endpoint + "?" + urlencode({"data": query}),
        headers={"User-Agent": "BangkokTrafficDSDE/0.1", "Accept-Encoding": "gzip"},
    )
    for attempt in range(3):
        try:
            with urlopen(request, timeout=210) as response:
                if response.headers.get("Content-Encoding") == "gzip":
                    with gzip.GzipFile(fileobj=response) as stream:
                        payload = json.load(stream)
                else:
                    payload = json.load(response)
            if "remark" in payload or "elements" not in payload:
                raise ValueError(payload.get("remark", "Missing Overpass elements"))
            return payload["elements"]
        except (URLError, TimeoutError, ValueError) as error:
            if isinstance(error, HTTPError) and error.code not in {429, 500, 502, 503, 504}:
                raise
            if attempt == 2:
                raise
            delay = 5 * (2 ** attempt)
            if isinstance(error, HTTPError):
                if error.code == 429:
                    delay = max(delay, 30)
                retry_after = error.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))
            print(f"Overpass request failed ({error}). Retrying in {delay}s.", flush=True)
            time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Limit the query to this many ways for a smoke test")
    parser.add_argument("--as-of", type=date.fromisoformat,
                        help="UTC snapshot date (requires a historical Overpass endpoint)")
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/osm"),
                        help="Directory for roads.csv")
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")
    if args.as_of and args.endpoint == ENDPOINT:
        parser.error("--as-of requires --endpoint with historical data support")

    snapshot = f'[date:"{args.as_of}T00:00:00Z"]' if args.as_of else ""
    header = f"[out:json][timeout:180]{snapshot};\n"
    area = (
        f"rel({BANGKOK_RELATION});\n"
        "map_to_area->.bangkok;\n"
    )
    if args.limit:
        queries = [f'{header}{area}way(area.bangkok)["highway"];out geom {args.limit};']
    else:
        boundary, = fetch(f"{header}rel({BANGKOK_RELATION});out bb;", args.endpoint)
        bounds = boundary["bounds"]
        grid_size = 4
        lat_step = (bounds["maxlat"] - bounds["minlat"]) / grid_size
        lon_step = (bounds["maxlon"] - bounds["minlon"]) / grid_size
        queries = []
        for row in range(grid_size):
            for column in range(grid_size):
                south = bounds["minlat"] + row * lat_step
                west = bounds["minlon"] + column * lon_step
                box = f"{south},{west},{south + lat_step},{west + lon_step}"
                queries.append(f'{header}{area}way(area.bangkok)({box})["highway"];out geom;')
    roads = {}
    workers = 3 if args.endpoint == ENDPOINT else 1
    with ThreadPoolExecutor(max_workers=workers) as executor:
        responses = executor.map(fetch, queries, [args.endpoint] * len(queries))
        for index, ways in enumerate(responses, 1):
            print(f"Received Bangkok roads, query {index}/{len(queries)}", flush=True)
            for way in ways:
                coordinates = [(node["lon"], node["lat"]) for node in way.get("geometry", [])]
                if len(coordinates) >= 2:
                    roads[way["id"]] = (way["tags"], coordinates)
    if not roads:
        parser.exit(1, "Overpass returned no Bangkok highway ways with geometry.\n")

    args.raw_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.raw_dir / ("roads.sample.csv" if args.limit else "roads.csv")
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["osm_way_id", "road_class", "road_name", "road_name_en", "ref",
                         "lanes", "lanes_forward", "lanes_backward", "oneway", "maxspeed",
                         "surface", "bridge", "tunnel", "layer", "geometry_wkt"])
        for way_id, (tags, coordinates) in sorted(roads.items()):
            points = ", ".join(f"{lon} {lat}" for lon, lat in coordinates)
            writer.writerow([way_id, *(tags.get(tag) for tag in ROAD_TAGS),
                             f"LINESTRING ({points})"])
    print(f"Saved {len(roads)} unique OSM road ways to {csv_path}")


if __name__ == "__main__":
    main()
