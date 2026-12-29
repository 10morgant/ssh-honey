import sqlite3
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
