"""Offline IP enrichment: location, network owner (ASN), Tor exit nodes and cloud providers.

Location uses a MaxMind-format database (DB-IP City Lite by default; set GEOIP_DB to use another file such as
MaxMind GeoLite2-City). The other files live next to it and are fetched by download_dbs.py:
dbip-asn-lite.mmdb (override with GEOIP_ASN_DB), tor-exits.txt and cloud-ranges.json.
"""

import datetime
import ipaddress
import json
import os
from functools import lru_cache
from pathlib import Path

import maxminddb

PATH = Path(os.environ.get("GEOIP_DB") or Path(__file__).resolve().parent / "data" / "dbip-city-lite.mmdb")
ASN_PATH = Path(os.environ.get("GEOIP_ASN_DB") or PATH.parent / "dbip-asn-lite.mmdb")
TOR_PATH = PATH.parent / "tor-exits.txt"
CLOUD_PATH = PATH.parent / "cloud-ranges.json"
ATTRIBUTION = "IP geolocation by DB-IP.com (CC BY 4.0)"

# Hosting providers recognised by AS number, for those that publish no address list
ASN_PROVIDERS = {
    14061: "DigitalOcean", 16276: "OVHcloud", 24940: "Hetzner", 63949: "Linode (Akamai)", 20473: "Vultr",
    8075: "Microsoft Azure", 45102: "Alibaba Cloud", 37963: "Alibaba Cloud", 132203: "Tencent Cloud",
    45090: "Tencent Cloud", 136907: "Huawei Cloud", 16509: "AWS", 14618: "AWS", 396982: "Google Cloud",
    13335: "Cloudflare", 51167: "Contabo", 31898: "Oracle Cloud",
}

_reader = _asn_reader = None
_tor = frozenset()
_cloud = {}     # IP version -> prefix length -> network address (int) -> provider
_stamp = None


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _mmdb(path, mtime):
    try:
        return maxminddb.open_database(path) if mtime else None
    except (OSError, ValueError, maxminddb.InvalidDatabaseError):
        return None


def _read_tor():
    try:
        return frozenset(ipaddress.ip_address(line.strip()).compressed
                         for line in TOR_PATH.read_text().splitlines() if line.strip() and not line.startswith("#"))
    except (OSError, ValueError):
        return frozenset()


def _read_cloud():
    index = {}
    try:
        providers = json.loads(CLOUD_PATH.read_text())
        for provider, prefixes in providers.items():
            for prefix in prefixes:
                net = ipaddress.ip_network(prefix, strict=False)
                index.setdefault(net.version, {}).setdefault(net.prefixlen, {})[int(net.network_address)] = provider
    except (OSError, ValueError, AttributeError):
        return {}
    return index


def _open():
    """(Re)open the data files when any of them appears, changes or disappears."""
    global _reader, _asn_reader, _tor, _cloud, _stamp
    stamp = tuple(_mtime(p) for p in (PATH, ASN_PATH, TOR_PATH, CLOUD_PATH))
    if stamp == _stamp:
        return
    _stamp = stamp
    lookup.cache_clear()
    network.cache_clear()
    for reader in (_reader, _asn_reader):
        if reader:
            reader.close()
    _reader, _asn_reader = _mmdb(PATH, stamp[0]), _mmdb(ASN_PATH, stamp[1])
    _tor, _cloud = _read_tor(), _read_cloud()


def _cloud_provider(addr):
    by_length = _cloud.get(addr.version, {})
    bits, value = addr.max_prefixlen, int(addr)
    for length in sorted(by_length, reverse=True):   # the most specific prefix wins
        shift = bits - length
        provider = by_length[length].get((value >> shift) << shift)
        if provider:
            return provider
    return None


@lru_cache(maxsize=50000)
def lookup(ip):
    """Return location details for an IP address, or None when unknown or private."""
    if not _reader:
        return None
    try:
        record = _reader.get(ip)
    except ValueError:
        return None
    location = (record or {}).get("location") or {}
    country = (record or {}).get("country") or {}
    if not country.get("iso_code"):
        return None
    names = lambda item: (item or {}).get("names", {}).get("en", "")
    return {
        "country_code": country["iso_code"],
        "country": names(country),
        "city": names(record.get("city")),
        "region": names((record.get("subdivisions") or [None])[0]),
        "lat": location.get("latitude"),
        "lon": location.get("longitude"),
    }


@lru_cache(maxsize=50000)
def network(ip):
    """Return {asn, org, tor, cloud} for an IP address, or None when nothing is known about it."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return None
    record = {}
    if _asn_reader:
        try:
            record = _asn_reader.get(ip) or {}
        except ValueError:
            pass
    asn = record.get("autonomous_system_number")
    tor = addr.compressed in _tor
    cloud = _cloud_provider(addr) or ASN_PROVIDERS.get(asn)
    if not (asn or tor or cloud):
        return None
    return {"asn": asn, "org": record.get("autonomous_system_organization") or "", "tor": tor, "cloud": cloud}


def status():
    _open()
    extras = {"asn": bool(_asn_reader), "tor": bool(_tor), "cloud": bool(_cloud)}
    if not _reader:
        return {"available": False, "path": str(PATH)} | extras
    meta = _reader.metadata()
    built = datetime.datetime.fromtimestamp(meta.build_epoch, datetime.timezone.utc).date().isoformat()
    return {"available": True, "type": meta.database_type, "built": built, "attribution": ATTRIBUTION} | extras


_open()
