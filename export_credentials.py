#!/usr/bin/env python3
"""Export every captured username/password attempt to CSV (stdout, or --output FILE)."""

import argparse
import csv
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def default_database():
    candidates = [Path(os.environ["DATA_DIR"]) / "honeypot.db"] if os.environ.get("DATA_DIR") else []
    candidates += [HERE / "data" / "honeypot.db", HERE / "honeypot.db"]
    return next((p for p in candidates if p.exists()), candidates[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=default_database(), help="database path (default: DATA_DIR, data/ or next to this script)")
    parser.add_argument("--output", "-o", type=Path, help="write to this file instead of stdout")
    parser.add_argument("--unique", action="store_true", help="one row per username/password pair with a count, most common first")
    args = parser.parse_args()
    if not args.database.exists():
        sys.exit(f"database not found: {args.database}")
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if args.unique:
            header = ["username", "password", "count", "first_seen", "last_seen"]
            rows = db.execute("SELECT username, data, COUNT(*), MIN(time), MAX(time) FROM events WHERE kind='login' "
                              "GROUP BY username, data ORDER BY COUNT(*) DESC, username, data")
        else:
            header = ["time", "ip", "username", "password", "session"]
            rows = db.execute("SELECT time, ip, username, data, session FROM events WHERE kind='login' ORDER BY id")
        out = open(args.output, "w", newline="", encoding="utf-8") if args.output else sys.stdout
        writer = csv.writer(out)
        writer.writerow(header)
        stamp = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        count = 0
        for row in rows:
            row = list(row)
            for i, name in enumerate(header):
                if name in ("time", "first_seen", "last_seen"):
                    row[i] = stamp(row[i])
            writer.writerow(row)
            count += 1
        if args.output:
            out.close()
            print(f"wrote {count} rows to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
