import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def download(year, output_dir, full):
    url = f"https://event.longdo.com/feed/{year}"
    mode = "full" if full else "sample"
    output_dir.mkdir(parents=True, exist_ok=True)
    extension = "csv" if full else "raw"
    raw_path = output_dir / f"events-{year}.{mode}.{extension}"
    metadata_path = raw_path.with_suffix(".json")
    request = Request(url, headers={"User-Agent": "BangkokTrafficDSDE/0.1"})
    sample_limit = 64 * 1024

    with urlopen(request, timeout=30) as response:
        metadata = {
            "source_url": url,
            "response_url": response.url,
            "http_status": response.status,
            "content_type": response.headers.get("Content-Type"),
            "content_encoding": response.headers.get("Content-Encoding"),
            "content_length": response.headers.get("Content-Length"),
            "mode": mode,
        }
        with tempfile.NamedTemporaryFile(dir=output_dir, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            try:
                if full:
                    shutil.copyfileobj(response, temporary)
                    metadata["truncated"] = False
                else:
                    sample = response.read(sample_limit + 1)
                    metadata["truncated"] = len(sample) > sample_limit
                    temporary.write(sample[:sample_limit])
                metadata["bytes_saved"] = temporary.tell()
                expected = metadata["content_length"]
                if full and expected and metadata["bytes_saved"] != int(expected):
                    raise OSError("Response ended before the advertised content length")
                temporary.close()
                os.replace(temporary_path, raw_path)
            finally:
                temporary_path.unlink(missing_ok=True)

    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {metadata['bytes_saved']} bytes to {raw_path} ({metadata['content_type']})")
    print(f"Response details saved to {metadata_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--output-dir", type=Path, default=Path("data/raw/longdo"))
    parser.add_argument("--full", action="store_true", help="Save the entire annual response")
    args = parser.parse_args()
    try:
        download(args.year, args.output_dir, args.full)
    except (OSError, URLError) as error:
        parser.exit(1, f"Longdo download failed: {error}\n")


if __name__ == "__main__":
    main()
