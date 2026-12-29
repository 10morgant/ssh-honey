"""Offline IP geolocation using a MaxMind-format database (DB-IP City Lite by default).

Set GEOIP_DB to use another .mmdb file, for example MaxMind GeoLite2-City.
"""

import datetime
import os
from functools import lru_cache
from pathlib import Path

import maxminddb

PATH = Path(os.environ.get("GEOIP_DB") or Path(__file__).resolve().parent / "data" / "dbip-city-lite.mmdb")
ATTRIBUTION = "IP geolocation by DB-IP.com (CC BY 4.0)"

_reader = None
_mtime = None


def _open():
    """(Re)open the database when the file appears, changes or disappears."""
    global _reader, _mtime
    try:
        mtime = PATH.stat().st_mtime
    except OSError:
        mtime = None
    if mtime == _mtime:
        return
    _mtime = mtime
    lookup.cache_clear()
    if _reader:
        _reader.close()
    try:
        _reader = maxminddb.open_database(PATH) if mtime else None
    except (OSError, ValueError, maxminddb.InvalidDatabaseError):
        _reader = None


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


def status():
    _open()
    if not _reader:
        return {"available": False, "path": str(PATH)}
    meta = _reader.metadata()
    built = datetime.datetime.fromtimestamp(meta.build_epoch, datetime.timezone.utc).date().isoformat()
    return {"available": True, "type": meta.database_type, "built": built, "attribution": ATTRIBUTION}


_open()
