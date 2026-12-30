#!/usr/bin/env python3
"""Append synthetic SSH session data to an existing honeypot database."""

import argparse
import random
import sqlite3
import time
from pathlib import Path


DEFAULT_DATABASE = Path(__file__).resolve().parent / "data/honeypot.db"
USERNAMES = ("root", "admin", "ubuntu", "user", "test", "oracle", "deploy")
PASSWORDS = ("password", "123456", "admin", "root", "ubuntu", "test", "letmein")
COMMANDS = ("whoami", "id", "pwd", "ls", "uname -a", "hostname", "cat notes.txt")
IP_PREFIXES = ("192.0.2", "198.51.100", "203.0.113")


def positive_int(value):
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def geo_pool(rng, size=150, per_country=8):
    """Random real public IPv4 addresses that the GeoIP database can place."""
    import geo

    if not geo.status()["available"]:
        raise SystemExit("--geo needs the GeoIP database: run python download_dbs.py")
    pool, countries = [], {}
    for _ in range(size * 2000):
        if len(pool) >= size:
            break
        ip = ".".join(str(rng.randint(1, 254)) for _ in range(4))
        place = geo.lookup(ip)
        if place and place.get("lat") is not None and countries.get(place["country_code"], 0) < per_country:
            countries[place["country_code"]] = countries.get(place["country_code"], 0) + 1
            pool.append(ip)
    if not pool:
        raise SystemExit("Could not find any locatable addresses in the GeoIP database")
    # Skewed weights so a few sources are repeat offenders, like real scanners.
    return pool, [1 / (rank + 1) for rank in range(len(pool))]


def seed_database(db, count, days, rng, now, ips=None):
    """Insert complete, chronological session histories in one transaction."""
    starts = sorted(rng.uniform(now - days * 86400, now) for _ in range(count))
    event_count = 0
    pool, weights = ips if ips else (None, None)
    with db:
        for started in starts:
            if pool:
                ip = rng.choices(pool, weights)[0]
            else:
                ip = f"{rng.choice(IP_PREFIXES)}.{rng.randint(1, 254)}"
            ended = min(started + rng.uniform(1, 300), now)
            session = db.execute(
                "INSERT INTO sessions(ip, started, ended) VALUES (?, ?, ?)",
                (ip, started, ended),
            ).lastrowid

            activity = []
            if rng.random() < 0.85:
                username = rng.choice(USERNAMES)
                for _ in range(rng.randint(1, 5)):
                    activity.append(("login", username, rng.choice(PASSWORDS)))
                if rng.random() < 0.7:
                    for _ in range(rng.randint(1, 8)):
                        activity.append(("command", "", rng.choice(COMMANDS)))

            times = sorted(rng.uniform(started, ended) for _ in activity)
            events = [(session, started, ip, "connect", "", "")]
            events.extend(
                (session, timestamp, ip, kind, username, data)
                for timestamp, (kind, username, data) in zip(times, activity)
            )
            events.append((session, ended, ip, "disconnect", "", ""))
            db.executemany(
                "INSERT INTO events(session, time, ip, kind, username, data) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                events,
            )
            event_count += len(events)
    return event_count


def main():
    parser = argparse.ArgumentParser(
        description="Append synthetic sessions and events to an existing honeypot database."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE,
                        help="database path (default: honeypot.db next to this script)")
    parser.add_argument("--count", type=positive_int, default=500,
                        help="number of sessions to add (default: 500)")
    parser.add_argument("--days", type=positive_int, default=7,
                        help="spread sessions over the last N days (default: 7)")
    parser.add_argument("--geo", action="store_true",
                        help="use real public IPs from around the world (needs the GeoIP "
                             "database) so the map is populated; default uses reserved "
                             "documentation addresses")
    parser.add_argument("--seed", type=int, help="random seed for reproducible data")
    args = parser.parse_args()
    rng = random.Random(args.seed)
    ips = geo_pool(rng) if args.geo else None

    try:
        # Do not silently create an empty database when the path is incorrect.
        with sqlite3.connect(args.database.resolve().as_uri() + "?mode=rw", uri=True) as db:
            events = seed_database(db, args.count, args.days, rng, time.time(), ips)
    except sqlite3.Error as exc:
        parser.exit(1, f"Could not seed database {args.database}: {exc}\n")
    print(f"Added {args.count} synthetic sessions and {events} events to {args.database}.")


if __name__ == "__main__":
    main()
