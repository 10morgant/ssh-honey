#!/usr/bin/env python3
"""Download the free DB-IP City Lite database into data/dbip-city-lite.mmdb.

IP geolocation data by DB-IP.com, licensed CC BY 4.0 (https://db-ip.com/db/lite.php).
DB-IP publishes a new file monthly; run this again whenever you want fresher data.
"""

import argparse
import gzip
import shutil
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

DEFAULT_TARGET = Path(__file__).resolve().parent / "data" / "dbip-city-lite.mmdb"
URL = "https://download.db-ip.com/free/dbip-city-lite-{month}.mmdb.gz"


def candidate_months(today):
    yield today.strftime("%Y-%m")
    previous = today.replace(day=1)
    yield (previous.replace(year=previous.year - 1, month=12) if previous.month == 1
           else previous.replace(month=previous.month - 1)).strftime("%Y-%m")


def download(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    for month in candidate_months(date.today()):
        url = URL.format(month=month)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "ssh-honey-geo-updater"})
            response = urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue  # this month's file is not published yet
            raise
        temporary = target.with_suffix(".part")
        with response, gzip.GzipFile(fileobj=response) as source, open(temporary, "wb") as out:
            shutil.copyfileobj(source, out)
        temporary.replace(target)
        return month
    raise SystemExit("No DB-IP City Lite file found for this or last month.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET, help="output path (default: %(default)s)")
    args = parser.parse_args()
    month = download(args.target)
    print(f"Saved DB-IP City Lite {month} to {args.target}", file=sys.stderr)


if __name__ == "__main__":
    main()
