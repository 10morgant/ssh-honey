import ipaddress
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import seed_data


SCHEMA = """
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sessions(id INTEGER PRIMARY KEY, ip TEXT, started REAL, ended REAL);
CREATE TABLE events(id INTEGER PRIMARY KEY, session INTEGER, time REAL,
    ip TEXT, kind TEXT, username TEXT, data TEXT);
"""


class SeedDataTests(unittest.TestCase):
    def test_histories_are_consistent_and_appended(self):
        db = sqlite3.connect(":memory:")
        db.executescript(SCHEMA)
        db.execute("INSERT INTO settings VALUES ('hostname', '\"example\"')")
        db.execute("INSERT INTO sessions VALUES (1, '127.0.0.1', 1, 2)")
        db.commit()
        now = 1_700_000_000
        count = seed_data.seed_database(db, 100, 7, random.Random(42), now)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 101)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM events").fetchone()[0], count)
        self.assertEqual(db.execute("SELECT value FROM settings").fetchone()[0], '"example"')

        networks = [ipaddress.ip_network(prefix + ".0/24") for prefix in seed_data.IP_PREFIXES]
        sessions = db.execute("SELECT id, ip, started, ended FROM sessions WHERE id != 1").fetchall()
        kinds_seen = set()
        for session, ip, started, ended in sessions:
            self.assertTrue(any(ipaddress.ip_address(ip) in network for network in networks))
            self.assertLessEqual(now - 7 * 86400, started)
            self.assertLessEqual(started, ended)
            self.assertLessEqual(ended, now)
            events = db.execute(
                "SELECT time, ip, kind, username, data FROM events WHERE session=? ORDER BY id",
                (session,),
            ).fetchall()
            self.assertEqual(events[0], (started, ip, "connect", "", ""))
            self.assertEqual(events[-1], (ended, ip, "disconnect", "", ""))
            self.assertEqual([event[0] for event in events], sorted(event[0] for event in events))
            for timestamp, event_ip, kind, username, data in events:
                self.assertEqual(event_ip, ip)
                self.assertTrue(started <= timestamp <= ended)
                kinds_seen.add(kind)
                if kind == "login":
                    self.assertIn(username, seed_data.USERNAMES)
                    self.assertIn(data, seed_data.PASSWORDS)
                elif kind == "command":
                    self.assertIn(data, seed_data.COMMANDS)
                    self.assertTrue(any(event[2] == "login" for event in events))
        self.assertEqual(kinds_seen, {"connect", "login", "command", "disconnect"})

    def test_cli_appends_and_rejects_missing_database_and_invalid_count(self):
        script = Path(seed_data.__file__)
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "honeypot.db"
            with sqlite3.connect(database) as db:
                db.executescript(SCHEMA)
            command = [sys.executable, str(script), "--database", str(database),
                       "--count", "3", "--days", "1", "--seed", "42"]
            for _ in range(2):
                result = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(database) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 6)
            invalid = subprocess.run(command + ["--count", "0"], capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            missing = Path(directory) / "missing.db"
            result = subprocess.run(
                [sys.executable, str(script), "--database", str(missing)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(missing.exists())

    def test_failed_insert_rolls_back_sessions(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE sessions(id INTEGER PRIMARY KEY, ip TEXT, started REAL, ended REAL)")
        with self.assertRaises(sqlite3.OperationalError):
            seed_data.seed_database(db, 1, 1, random.Random(1), 1_700_000_000)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
