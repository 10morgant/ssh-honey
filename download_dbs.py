#!/usr/bin/env python3
"""Download the offline IP data the dashboard uses: location, network owner (ASN), Tor exits and cloud ranges.

Files are written next to the GeoIP database (data/ by default, or wherever GEOIP_DB points). Run it again
whenever you want fresher data; the running honeypot picks up changes without a restart.

  city   DB-IP City Lite, dbip-city-lite.mmdb  (monthly)
  asn    DB-IP ASN Lite, dbip-asn-lite.mmdb    (monthly)
  tor    Tor Project exit node list, tor-exits.txt
  cloud  published address ranges of AWS, Google Cloud, Oracle Cloud and Cloudflare, cloud-ranges.json

DB-IP data is licensed CC BY 4.0 (https://db-ip.com/db/lite.php).
"""

import argparse
import gzip
import ipaddress
import json
import shutil
import sys
import urllib.error
import urllib.request
from datetime import date

import geo

DBIP_URL = "https://download.db-ip.com/free/dbip-{name}-lite-{month}.mmdb.gz"
TOR_URL = "https://check.torproject.org/torbulkexitlist"
HEADERS = {"User-Agent": "ssh-honey-db-downloader"}


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60)


def write_atomic(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(target)


def candidate_months(today):
    yield today.strftime("%Y-%m")
    previous = today.replace(day=1)
    yield (previous.replace(year=previous.year - 1, month=12) if previous.month == 1
           else previous.replace(month=previous.month - 1)).strftime("%Y-%m")


def download_dbip(name, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    for month in candidate_months(date.today()):
        try:
            response = fetch(DBIP_URL.format(name=name, month=month))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue  # this month's file is not published yet
            raise
        temporary = target.with_suffix(".part")
        with response, gzip.GzipFile(fileobj=response) as source, open(temporary, "wb") as out:
            shutil.copyfileobj(source, out)
        temporary.replace(target)
        return f"{month} to {target}"
    raise RuntimeError(f"no DB-IP {name} file found for this or last month")


def download_city():
    return "DB-IP City Lite " + download_dbip("city", geo.PATH)


def download_asn():
    return "DB-IP ASN Lite " + download_dbip("asn", geo.ASN_PATH)


def lines_of(*urls):
    out = []
    for url in urls:
        with fetch(url) as response:
            out += [line.strip() for line in response.read().decode().splitlines() if line.strip()]
    return out


def download_tor():
    addresses = sorted({ipaddress.ip_address(a).compressed for a in lines_of(TOR_URL) if not a.startswith("#")})
    if not addresses:
        raise RuntimeError("the Tor exit list was empty")
    write_atomic(geo.TOR_PATH, "\n".join(addresses).encode() + b"\n")
    return f"{len(addresses)} Tor exit addresses to {geo.TOR_PATH}"


def json_of(url):
    with fetch(url) as response:
        return json.load(response)


def aws():
    data = json_of("https://ip-ranges.amazonaws.com/ip-ranges.json")
    return [p["ip_prefix"] for p in data["prefixes"]] + [p["ipv6_prefix"] for p in data["ipv6_prefixes"]]


def google():
    return [p.get("ipv4Prefix") or p["ipv6Prefix"] for p in json_of("https://www.gstatic.com/ipranges/cloud.json")["prefixes"]]


def oracle():
    return [c["cidr"] for r in json_of("https://docs.oracle.com/iaas/tools/public_ip_ranges.json")["regions"] for c in r["cidrs"]]


def cloudflare():
    return lines_of("https://www.cloudflare.com/ips-v4", "https://www.cloudflare.com/ips-v6")


CLOUD_SOURCES = {"AWS": aws, "Google Cloud": google, "Oracle Cloud": oracle, "Cloudflare": cloudflare}


def download_cloud():
    try:
        ranges = json.loads(geo.CLOUD_PATH.read_text())  # a provider that fails keeps its previous ranges
    except (OSError, ValueError):
        ranges = {}
    failed = []
    for provider, source in CLOUD_SOURCES.items():
        try:
            ranges[provider] = sorted({ipaddress.ip_network(c, strict=False).compressed for c in source()})
        except Exception as exc:
            failed.append(f"{provider} ({exc})")
    if not ranges:
        raise RuntimeError("no cloud ranges could be downloaded: " + ", ".join(failed))
    write_atomic(geo.CLOUD_PATH, json.dumps(ranges, separators=(",", ":")).encode())
    note = f" (kept old data for: {', '.join(failed)})" if failed else ""
    return f"{sum(map(len, ranges.values()))} ranges from {len(ranges)} providers to {geo.CLOUD_PATH}{note}"


TASKS = {"city": download_city, "asn": download_asn, "tor": download_tor, "cloud": download_cloud}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("only", nargs="*", choices=list(TASKS), metavar="{" + ",".join(TASKS) + "}",
                        help="what to download (default: everything)")
    failures = 0
    for name in parser.parse_args().only or TASKS:
        try:
            print(f"{name}: {TASKS[name]()}", file=sys.stderr)
        except Exception as exc:
            failures += 1
            print(f"{name}: FAILED: {exc}", file=sys.stderr)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
