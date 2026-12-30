import asyncio
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer
from typer.testing import CliRunner
import typer

import main


def fresh_db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE sessions(id INTEGER PRIMARY KEY, ip TEXT, started REAL, ended REAL);
    CREATE TABLE events(id INTEGER PRIMARY KEY, session INTEGER, time REAL, ip TEXT, kind TEXT, username TEXT, data TEXT);
    CREATE TABLE api_tokens(id INTEGER PRIMARY KEY, name TEXT, hash TEXT UNIQUE, created REAL, last_used REAL);
    CREATE TABLE dashboard_sessions(key TEXT PRIMARY KEY, expires REAL);
    """)
    return db


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.patches = [mock.patch.object(main, "db", fresh_db()), mock.patch.object(main, "PASSWORD", "correct horse"),
                        mock.patch.object(main, "web_sessions", {}), mock.patch.object(main, "failures", {})]
        for p in self.patches:
            p.start()
        self.client = TestClient(TestServer(main.make_app()))
        await self.client.start_server()
        self.client.session.cookie_jar.clear()

    async def asyncTearDown(self):
        await self.client.close()
        for p in self.patches:
            p.stop()

    async def login(self, password="correct horse", **extra):
        return await self.client.post("/login", data={"username": "admin", "password": password, **extra}, allow_redirects=False)

    async def test_anonymous_requests_are_rejected(self):
        page = await self.client.get("/#/stats", allow_redirects=False)
        self.assertEqual(page.status, 303)
        self.assertEqual(page.headers["Location"], "/login")
        deep = await self.client.get("/api/sessions?limit=1", allow_redirects=False)
        self.assertEqual(deep.status, 401)
        self.assertIsNone(deep.headers.get("WWW-Authenticate"))  # no browser password popup
        css = await self.client.get("/palette.css")
        self.assertEqual(css.status, 200)

    async def test_login_sets_cookie_and_logout_clears_it(self):
        bad = await self.login("wrong")
        self.assertEqual(bad.status, 401)
        self.assertNotIn("session", self.client.session.cookie_jar.filter_cookies(self.client.make_url("/")))

        ok = await self.login(next="/?x=1#/map/DE")
        self.assertEqual(ok.status, 303)
        self.assertEqual(ok.headers["Location"], "/?x=1#/map/DE")
        cookie = ok.cookies["session"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual((await self.client.get("/api/settings")).status, 200)

        out = await self.client.post("/logout", allow_redirects=False)
        self.assertEqual(out.status, 303)
        self.assertEqual((await self.client.get("/api/settings")).status, 401)

    async def test_next_must_be_a_local_path(self):
        for target in ("https://evil.example/", "//evil.example/x", "evil"):
            r = await self.login(next=target)
            self.assertEqual(r.headers["Location"], "/", target)
            await self.client.post("/logout", allow_redirects=False)

    async def test_lockout_after_repeated_failures(self):
        for _ in range(main.LOCKOUT_TRIES):
            self.assertEqual((await self.login("wrong")).status, 401)
        locked = await self.login("correct horse")
        self.assertEqual(locked.status, 429)
        self.assertIn("Try again", await locked.text())
        token = await self.client.get("/api/settings", headers={"Authorization": "Bearer shk_nope"})
        self.assertEqual(token.status, 429)
        main.failures.clear()
        self.assertEqual((await self.login()).status, 303)

    async def test_api_tokens(self):
        no_session = await self.client.post("/api/tokens", json={"name": "ci"})
        self.assertEqual(no_session.status, 401)
        await self.login()
        created = await self.client.post("/api/tokens", json={"name": "ci"})
        self.assertEqual(created.status, 201)
        body = await created.json()
        self.assertTrue(body["token"].startswith(main.TOKEN_PREFIX))
        listed = await (await self.client.get("/api/tokens")).json()
        self.assertEqual([t["name"] for t in listed], ["ci"])
        self.assertNotIn("token", listed[0])
        self.assertNotIn("hash", listed[0])
        stored = main.db.execute("SELECT hash FROM api_tokens").fetchone()[0]
        self.assertNotEqual(stored, body["token"])

        self.client.session.cookie_jar.clear()
        bearer = {"Authorization": f"Bearer {body['token']}"}
        self.assertEqual((await self.client.get("/api/settings", headers=bearer)).status, 200)
        self.assertEqual((await self.client.get("/api/tokens", headers=bearer)).status, 403)
        self.assertEqual((await self.client.post("/api/tokens", json={"name": "x"}, headers=bearer)).status, 403)
        wrong = {"Authorization": f"Bearer {body['token'][:-1]}x"}
        self.assertEqual((await self.client.get("/api/settings", headers=wrong)).status, 401)
        self.assertIsNotNone(main.db.execute("SELECT last_used FROM api_tokens").fetchone()[0])

        await self.login()
        gone = await self.client.delete(f"/api/tokens/{body['id']}")
        self.assertEqual(gone.status, 200)
        self.assertEqual(await gone.json(), [])
        self.client.session.cookie_jar.clear()
        self.assertEqual((await self.client.get("/api/settings", headers=bearer)).status, 401)

    async def test_credentials_lists_every_pair_with_counts(self):
        await self.login()
        now = main.time.time()
        rows = [(1, now, "1.1.1.1", "root", "123456"), (1, now, "1.1.1.1", "root", "123456"),
                (2, now, "2.2.2.2", "root", "123456"), (2, now - 400 * 86400, "2.2.2.2", "admin", "admin"),
                (3, now, "3.3.3.3", "admin", "50%")]
        with main.db:
            main.db.executemany("INSERT INTO events(session,time,ip,kind,username,data) VALUES(?,?,?,'login',?,?)",
                                [(s, t, ip, u, d) for s, t, ip, u, d in rows])
        body = await (await self.client.get("/api/credentials")).json()
        self.assertEqual((body["total"], body["attempts"]), (3, 5))
        self.assertEqual(body["pairs"][0]["username"], "root")
        self.assertEqual((body["pairs"][0]["n"], body["pairs"][0]["ips"]), (3, 2))
        year = await (await self.client.get("/api/credentials?period=1y")).json()
        self.assertEqual(year["total"], 2)
        found = await (await self.client.get("/api/credentials?q=%25&limit=1")).json()  # % is literal
        self.assertEqual([p["password"] for p in found["pairs"]], ["50%"])
        self.assertEqual((await self.client.get("/api/credentials?sort=nope")).status, 400)

    async def test_commands_lists_every_command_with_counts(self):
        await self.login()
        now = main.time.time()
        rows = [(1, now, "1.1.1.1", "command", "uname -a"), (2, now, "2.2.2.2", "command", "uname -a"),
                (2, now - 400 * 86400, "2.2.2.2", "command", "ls"), (3, now, "3.3.3.3", "login", "uname")]
        with main.db:
            main.db.executemany("INSERT INTO events(session,time,ip,kind,data) VALUES(?,?,?,?,?)", rows)
        body = await (await self.client.get("/api/commands")).json()
        self.assertEqual((body["total"], body["attempts"]), (2, 3))
        top = body["commands"][0]
        self.assertEqual((top["command"], top["n"], top["ips"]), ("uname -a", 2, 2))
        found = await (await self.client.get("/api/commands?q=uname&period=1y")).json()
        self.assertEqual([c["command"] for c in found["commands"]], ["uname -a"])
        self.assertEqual((await self.client.get("/api/commands?sort=password")).status, 400)

    async def test_dashboard_serves_built_app_with_route_fallback(self):
        await self.login()
        with tempfile.TemporaryDirectory() as tmp:
            web_dir = Path(tmp)
            (web_dir / "assets").mkdir()
            (web_dir / "index.html").write_text("<p>app</p>")
            (web_dir / "assets" / "a.js").write_text("js")
            with mock.patch.object(main, "WEB", web_dir):
                self.assertEqual(await (await self.client.get("/sessions/7")).text(), "<p>app</p>")
                self.assertEqual(await (await self.client.get("/assets/a.js")).text(), "js")
                self.assertEqual((await self.client.get("/api/nope")).status, 404)
                self.assertEqual(await (await self.client.get("/..%2fsecret")).text(), "<p>app</p>")

    async def test_session_expires(self):
        await self.login()
        for cookie in main.web_sessions:
            main.web_sessions[cookie] = 1
        self.assertEqual((await self.client.get("/api/settings")).status, 401)
        self.assertEqual(main.web_sessions, {})


class PortTests(unittest.IsolatedAsyncioTestCase):
    async def test_listens_on_every_port_and_rolls_back_on_failure(self):
        with mock.patch.object(main, "SSH_HOST", "127.0.0.1"), mock.patch.object(main, "SSH_PORTS", [22, 2222]), \
             mock.patch.object(main, "host_key_file", lambda kind=None: "host.key"), \
             mock.patch.object(main.asyncssh, "create_server") as create:
            servers = []

            async def fail_second(_cls, host, port, **kw):
                if len(servers) == 1:
                    raise OSError(98, "Address already in use")
                servers.append(mock.Mock(host=host, port=port))
                return servers[-1]
            create.side_effect = fail_second
            with self.assertRaises(OSError) as ctx:
                await main.start_ssh()
            self.assertIn("port 2222", str(ctx.exception))
            self.assertEqual(main.ssh_servers, [])
            servers[0].close.assert_called_once()

            async def succeed(_cls, host, port, **kw):
                return mock.Mock(host=host, port=port)
            create.side_effect = succeed
            await main.start_ssh()
            self.assertEqual([(s.host, s.port) for s in main.ssh_servers], [("127.0.0.1", 22), ("127.0.0.1", 2222)])
            await main.stop_ssh()
            self.assertEqual(main.ssh_servers, [])


class CliTests(unittest.TestCase):
    def run_cli(self, *args, **env):
        app = typer.Typer()
        app.command()(main.cli)
        with mock.patch.object(main, "main", side_effect=KeyboardInterrupt):
            return CliRunner().invoke(app, list(args), env={"ADMIN_PASSWORD": "correct horse", **env})

    def test_ports_are_collected_from_repeated_flags(self):
        result = self.run_cli("-p", "22", "--port", "2222", "-p", "22", "--dashboard-port", "9000")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(main.SSH_PORTS, [22, 2222])
        self.assertEqual(main.DASHBOARD_PORT, 9000)

    def test_rejects_short_password_and_port_clash(self):
        self.assertNotEqual(self.run_cli(ADMIN_PASSWORD="short").exit_code, 0)
        clash = self.run_cli("-p", "8080")
        self.assertNotEqual(clash.exit_code, 0)
        self.assertIn("also an SSH port", clash.output)


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    """Drive the honeypot with a real asyncssh client and check what gets recorded."""

    async def asyncSetUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        key = main.asyncssh.generate_private_key("ssh-ed25519")
        key.write_private_key(f"{self.tmp.name}/host.key")
        self.patches = [mock.patch.object(main, "db", fresh_db()), mock.patch.object(main, "PASSWORD", "correct horse"),
                        mock.patch.object(main, "web_sessions", {}), mock.patch.object(main, "SSH_HOST", "127.0.0.1"),
                        mock.patch.object(main, "SSH_PORTS", [0]), mock.patch.object(main, "host_key_file", lambda kind=None: f"{self.tmp.name}/host.key"),
                        mock.patch.dict(main.cfg, {"accept_after": 1, "auth_mode": "attempt", "pubkey_auth": True})]
        for p in self.patches:
            p.start()
        main.db.executescript("ALTER TABLE sessions ADD COLUMN port INTEGER; ALTER TABLE sessions ADD COLUMN client TEXT;"
                              "ALTER TABLE sessions ADD COLUMN hassh TEXT; ALTER TABLE sessions ADD COLUMN username TEXT; ALTER TABLE sessions ADD COLUMN term TEXT;"
                              "CREATE TABLE fingerprints(hassh TEXT PRIMARY KEY, kex TEXT, enc TEXT, mac TEXT, cmp TEXT, host_key_algs TEXT, first_seen REAL);")
        await main.start_ssh()
        self.port = main.ssh_servers[0].sockets[0].getsockname()[1]
        self.client = TestClient(TestServer(main.make_app()))
        await self.client.start_server()
        await self.client.post("/login", data={"username": "admin", "password": "correct horse"}, allow_redirects=False)

    async def asyncTearDown(self):
        await self.client.close()
        await main.stop_ssh()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    async def test_session_metadata_and_related(self):
        async with await main.asyncssh.connect("127.0.0.1", self.port, username="root", password="hunter2", known_hosts=None, client_keys=None,
                                               client_version="EvilBot_1.0", env={"LANG": "C.UTF-8"}) as conn:
            result = await conn.run("uname -a", term_type="xterm", term_size=(100, 30))
            self.assertIn("Linux", result.stdout)
            with self.assertRaises(main.asyncssh.ChannelOpenError):
                await conn.start_sftp_client()
        await asyncio.sleep(0.1)
        rows = await (await self.client.get("/api/sessions")).json()
        s = rows["sessions"][0]
        self.assertEqual(s["port"], self.port)
        self.assertEqual(s["client"], "SSH-2.0-EvilBot_1.0")
        self.assertRegex(s["hassh"], r"^[0-9a-f]{32}$")
        self.assertEqual(s["username"], "root")
        self.assertEqual(s["term"], "xterm 100x30")
        detail = await (await self.client.get(f"/api/sessions/{s['id']}")).json()
        kinds = {e["kind"]: e for e in detail["events"]}
        self.assertEqual(kinds["env"]["data"], "LANG=C.UTF-8")
        self.assertEqual(kinds["auth"]["data"], "password")
        self.assertEqual(kinds["subsystem"]["data"], "sftp")
        self.assertEqual(kinds["connect"]["data"], f"port {self.port}")
        self.assertEqual(kinds["request"]["data"], "exec")
        self.assertRegex(kinds["negotiated"]["data"], r"^\S+sha256 \S+ \S+ none$")
        self.assertEqual(detail["keys"], [])
        fp = detail["related"]["fingerprint"]
        self.assertIn("curve25519-sha256", fp["kex"])
        self.assertEqual(detail["related"]["hassh"]["sessions"], 0)

        # a second visit from "another bot" with the same library but a different banner is linked by fingerprint
        async with await main.asyncssh.connect("127.0.0.1", self.port, username="admin", password="b", known_hosts=None, client_keys=None, client_version="OpenSSH_9.9"):
            pass
        await asyncio.sleep(0.1)
        detail = await (await self.client.get(f"/api/sessions/{s['id']}")).json()
        self.assertEqual(detail["related"]["hassh"]["sessions"], 1)
        self.assertEqual(sorted(c["name"] for c in detail["related"]["hassh"]["clients"]), ["SSH-2.0-EvilBot_1.0", "SSH-2.0-OpenSSH_9.9"])
        self.assertEqual(detail["related"]["client"]["sessions"], 0)
        self.assertEqual(detail["related"]["ip"]["sessions"], 1)
        by_fp = await (await self.client.get(f"/api/sessions?hassh={s['hassh']}")).json()
        self.assertEqual(by_fp["total"], 2)
        by_client = await (await self.client.get("/api/sessions?client=SSH-2.0-OpenSSH_9.9")).json()
        self.assertEqual(by_client["total"], 1)
        # a client offering a key: the key is listed with how widely it has been seen, and sessions can be found by it
        key = main.asyncssh.generate_private_key("ssh-ed25519")
        for _ in range(2):
            async with await main.asyncssh.connect("127.0.0.1", self.port, username="git", client_keys=[key], agent_path=None, password="x", known_hosts=None):
                pass
        await asyncio.sleep(0.1)
        latest = (await (await self.client.get("/api/sessions?limit=1")).json())["sessions"][0]
        detail = await (await self.client.get(f"/api/sessions/{latest['id']}")).json()
        self.assertEqual(len(detail["keys"]), 1)
        self.assertEqual(detail["keys"][0]["key"], f"ssh-ed25519 {key.get_fingerprint()}")
        self.assertEqual(detail["keys"][0]["sessions"], 2)
        by_key = await (await self.client.get("/api/sessions", params={"pubkey": f"ssh-ed25519 {key.get_fingerprint()}"})).json()
        self.assertEqual(by_key["total"], 2)
        stats = await (await self.client.get("/api/stats/detail?period=24h")).json()
        self.assertEqual(stats["fingerprints"][0]["n"], 4)
        self.assertEqual(stats["fingerprints"][0]["ips"], 1)
        self.assertEqual(stats["ports"], [{"name": f"port {self.port}", "n": 4}])
