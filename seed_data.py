#!/usr/bin/env python3
"""Append synthetic SSH session data to an existing honeypot database."""

import argparse
import random
import sqlite3
import time
from pathlib import Path


DEFAULT_DATABASE = Path(__file__).resolve().parent / "honeypot.db"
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


def seed_database(db, count, days, rng, now):
    """Insert complete, chronological session histories in one transaction."""
    starts = sorted(rng.uniform(now - days * 86400, now) for _ in range(count))
    event_count = 0
    with db:
        for started in starts:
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
    parser.add_argument("--seed", type=int, help="random seed for reproducible data")
    args = parser.parse_args()

    try:
        # Do not silently create an empty database when the path is incorrect.
        with sqlite3.connect(args.database.resolve().as_uri() + "?mode=rw", uri=True) as db:
            events = seed_database(db, args.count, args.days, random.Random(args.seed), time.time())
    except sqlite3.Error as exc:
        parser.exit(1, f"Could not seed database {args.database}: {exc}\n")
    print(f"Added {args.count} synthetic sessions and {events} events to {args.database}.")


if __name__ == "__main__":
    main()
