#!/usr/bin/env python3
"""Async SSH honeypot + dashboard.  pip install asyncssh aiohttp
ADMIN_PASSWORD=change-me python app.py   -> SSH :2222, UI http://127.0.0.1:8080 (user: admin)
"""
import asyncio, base64, hmac, json, os, random, re, sqlite3, time
from collections import Counter
from pathlib import Path

import asyncssh
from aiohttp import web

BASE = Path(__file__).parent
PASSWORD = os.environ.get("ADMIN_PASSWORD", "changeme")

DEFAULTS = {
    # identity
    "hostname": "web01",
    "banner": "OpenSSH_8.9p1 Ubuntu-3ubuntu0.6",
    "kernel": "5.15.0-91-generic",
    "pre_login_banner": "",   # shown before authentication
    "motd": "",               # shown after an interactive login
    # listener (changing these restarts the SSH listener)
    "ssh_port": 2222,
    "login_timeout": 20,
    "host_key_type": "rsa",
    "kex_algs": [], "encryption_algs": [], "mac_algs": [],  # empty = library defaults
    # authentication
    "auth_mode": "attempt",   # attempt | random | list | none
    "accept_after": 1,        # attempt: the try that succeeds; random: lowest try
    "accept_after_max": 5,    # random: highest try
    "allowed_users": [], "allowed_passwords": [],  # list mode; empty = any
    "denied_users": [],       # always refused (except in none mode, where all are)
    "password_auth": True,
    "pubkey_auth": False,     # offer public-key auth; offered keys are logged
    "pubkey_accept": False,
    "max_auth_tries": 6,
    "auth_delay_ms": 0,       # pause before every auth reply (tarpit)
    # shell and sessions
    "shell_enabled": True,
    "allow_exec": True,
    "unknown_command": "not_found",  # not_found | silent
    "idle_timeout": 120,
    "session_seconds": 300,
    "max_commands": 200,
    "max_sessions": 50,
    "max_sessions_per_ip": 5,
    "retention_days": 30,
    "blocked_ips": [],
    "commands": {
        "ls": "backup.sh  notes.txt",
        "cat notes.txt": "TODO: rotate backups",
    },
}
RESTART_KEYS = {"ssh_port", "banner", "login_timeout", "host_key_type", "kex_algs", "encryption_algs", "mac_algs"}
# key -> (min, max) for ints, choices for strings, max length for text
LIMITS = {
    "ssh_port": (1, 65535), "login_timeout": (1, 600), "accept_after": (1, 100), "accept_after_max": (1, 100),
    "max_auth_tries": (1, 100), "auth_delay_ms": (0, 30000), "idle_timeout": (1, 86400),
    "session_seconds": (1, 86400), "max_commands": (1, 10000), "max_sessions": (1, 10000),
    "max_sessions_per_ip": (1, 10000), "retention_days": (1, 3650),
    "host_key_type": ("rsa", "ed25519", "ecdsa"), "auth_mode": ("attempt", "random", "list", "none"),
    "unknown_command": ("not_found", "silent"),
    "hostname": 63, "banner": 100, "kernel": 64, "pre_login_banner": 2000, "motd": 2000,
}
HOST_KEYS = {"rsa": ("ssh-rsa", "host.key"), "ed25519": ("ssh-ed25519", "host_ed25519.key"),
             "ecdsa": ("ecdsa-sha2-nistp256", "host_ecdsa.key")}

db = sqlite3.connect(BASE / "honeypot.db")
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, ip TEXT, started REAL, ended REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, session INTEGER, time REAL,
  ip TEXT, kind TEXT, username TEXT, data TEXT);
""")
cfg = DEFAULTS | {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT * FROM settings")}
sockets, active, active_by_ip = set(), set(), Counter()
ssh_server = None


def query(sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


def log(session, ip, kind, data="", username=""):
    event = dict(session=session, time=time.time(), ip=ip, kind=kind, username=username, data=data[:1024])
    with db:
        db.execute("INSERT INTO events(session,time,ip,kind,username,data) "
                   "VALUES(:session,:time,:ip,:kind,:username,:data)", event)
    for ws in list(sockets):
        asyncio.create_task(push(ws, event))


async def push(ws, event):
    try:
        await ws.send_json(event)
    except Exception:
        sockets.discard(ws)


class SSH(asyncssh.SSHServer):
    sid = None

    def connection_made(self, conn):
        self.conn, self.tries, self.counted, self.bannered = conn, 0, False, False
        self.ip = conn.get_extra_info("peername")[0]
        self.threshold = (random.randint(cfg["accept_after"], max(cfg["accept_after"], cfg["accept_after_max"]))
                          if cfg["auth_mode"] == "random" else cfg["accept_after"])
        if (self.ip in cfg["blocked_ips"] or len(active) >= cfg["max_sessions"]
                or active_by_ip[self.ip] >= cfg["max_sessions_per_ip"]):
            conn.abort()
            return
        with db:
            self.sid = db.execute("INSERT INTO sessions(ip,started) VALUES(?,?)",
                                  (self.ip, time.time())).lastrowid
        active.add(self.sid)
        active_by_ip[self.ip] += 1
        self.counted = True
        conn.set_extra_info(sid=self.sid)
        log(self.sid, self.ip, "connect")

    def connection_lost(self, exc):
        if self.counted:
            active_by_ip[self.ip] -= 1
            if not active_by_ip[self.ip]:
                del active_by_ip[self.ip]
        if self.sid:
            active.discard(self.sid)
            with db:
                db.execute("UPDATE sessions SET ended=? WHERE id=?", (time.time(), self.sid))
            log(self.sid, self.ip, "disconnect")

    def begin_auth(self, username):
        if not self.bannered:
            self.bannered = True
            log(self.sid, self.ip, "client", str(self.conn.get_extra_info("client_version") or ""))
            if cfg["pre_login_banner"]:
                self.conn.send_auth_banner(cfg["pre_login_banner"].replace("\n", "\r\n") + "\r\n")
        return True

    def password_auth_supported(self):
        return cfg["password_auth"] and cfg["auth_mode"] != "none"

    def public_key_auth_supported(self):
        return cfg["pubkey_auth"] and cfg["auth_mode"] != "none"

    def kbdint_auth_supported(self):
        return False

    def refuse(self):
        if self.tries >= cfg["max_auth_tries"]:
            asyncio.get_running_loop().call_soon(
                self.conn.disconnect, asyncssh.DISC_NO_MORE_AUTH_METHODS_AVAILABLE,
                "Too many authentication failures")
        return False

    def user_ok(self, username):
        if username in cfg["denied_users"]:
            return False
        return not cfg["allowed_users"] or username in cfg["allowed_users"]

    def accepts(self, username, password):
        mode = cfg["auth_mode"]
        if mode == "none" or username in cfg["denied_users"]:
            return False
        if mode == "list":
            return self.user_ok(username) and (not cfg["allowed_passwords"] or password in cfg["allowed_passwords"])
        return self.tries >= self.threshold

    async def validate_password(self, username, password):
        self.tries += 1
        log(self.sid, self.ip, "login", password, username[:64])
        if cfg["auth_delay_ms"]:
            await asyncio.sleep(cfg["auth_delay_ms"] / 1000)
        if self.accepts(username, password):
            return True
        return self.refuse()

    async def validate_public_key(self, username, key):
        self.tries += 1
        log(self.sid, self.ip, "pubkey", f"{key.algorithm.decode()} {key.get_fingerprint()}", username[:64])
        if cfg["auth_delay_ms"]:
            await asyncio.sleep(cfg["auth_delay_ms"] / 1000)
        return True if cfg["pubkey_accept"] and self.user_ok(username) else self.refuse()

    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        log(self.sid, self.ip, "forward", f"{dest_host}:{dest_port}")
        return False


def home(user):
    return "/root" if user == "root" else f"/home/{user}"


def run(command, user="root"):
    command = " ".join(command.split())
    if not command:
        return ""
    if command in cfg["commands"]:
        return cfg["commands"][command] + "\n"
    words = command.split()
    host, kernel = cfg["hostname"], cfg["kernel"]
    builtin = {
        "whoami": user,
        "id": "uid=0(root) gid=0(root) groups=0(root)" if user == "root"
              else f"uid=1000({user}) gid=1000({user}) groups=1000({user})",
        "pwd": home(user),
        "hostname": host,
        "uname": "Linux",
        "uname -a": f"Linux {host} {kernel} #1 SMP x86_64 GNU/Linux",
        "uname -r": kernel,
        "uname -n": host,
        "uname -s": "Linux",
        "uname -m": "x86_64",
    }
    if command in builtin:
        return builtin[command] + "\n"
    if words[0] == "echo":
        return " ".join(words[1:]) + "\n"
    if words[0] == "cd":
        return ""
    return "" if cfg["unknown_command"] == "silent" else f"bash: {words[0]}: command not found\n"


async def shell(process):
    sid, ip = process.get_extra_info("sid"), process.get_extra_info("peername")[0]
    user = (process.get_extra_info("username") or "root")[:64]
    try:
        async with asyncio.timeout(cfg["session_seconds"]):
            if process.command is not None:
                log(sid, ip, "command", process.command)
                if cfg["allow_exec"]:
                    process.stdout.write(run(process.command, user))
                else:
                    process.stderr.write("This account is currently not available.\n")
                return
            if not cfg["shell_enabled"]:
                process.stdout.write("This account is currently not available.\n")
                return
            if cfg["motd"]:
                process.stdout.write(cfg["motd"] + "\n")
            prompt = f"{user}@{cfg['hostname']}:~{'#' if user == 'root' else '$'} "
            for _ in range(cfg["max_commands"]):
                process.stdout.write(prompt)
                try:
                    line = await asyncio.wait_for(process.stdin.readline(), cfg["idle_timeout"])
                except (asyncssh.BreakReceived, asyncssh.SignalReceived):
                    process.stdout.write("^C\n")
                    continue
                except asyncssh.TerminalSizeChanged:
                    continue
                except TimeoutError:
                    process.stdout.write("\ntimed out waiting for input: auto-logout\n")
                    break
                command = line.strip()
                if not line or command in ("exit", "logout"):
                    break
                if command:
                    log(sid, ip, "command", command)
                    process.stdout.write(run(command, user))
    except (TimeoutError, asyncssh.Error, OSError):
        pass
    finally:
        process.exit(0)


@web.middleware
async def auth(request, handler):
    expected = "Basic " + base64.b64encode(f"admin:{PASSWORD}".encode()).decode()
    if not hmac.compare_digest(request.headers.get("Authorization", "").encode(), expected.encode()):
        return web.Response(status=401, headers={"WWW-Authenticate": "Basic"})
    return await handler(request)


async def index(request):
    return web.FileResponse(BASE / "index.html")


async def palette(request):
    return web.FileResponse(BASE / "palette.css")


async def stats(request):
    period = request.query.get("period", "24h")
    periods = {
        "24h": (86400, 3600),
        "30d": (30 * 86400, 86400),
        "1y": (365 * 86400, 7 * 86400),
    }
    if period not in periods:
        raise web.HTTPBadRequest(text="period must be 24h, 30d, or 1y")
    duration, step = periods[period]
    now = time.time()
    requested_start = now - duration
    coverage_start = max(requested_start, now - cfg["retention_days"] * 86400)
    bucket_count = max(1, (int(now - coverage_start) + step - 1) // step)
    timeline = [{"time": coverage_start + i * step, "connections": 0}
                for i in range(bucket_count)]
    for item in query(
            "SELECT CAST((time-?)/? AS INTEGER) bucket, COUNT(*) n FROM events "
            "WHERE kind='connect' AND time>=? GROUP BY bucket",
            coverage_start, step, coverage_start):
        if 0 <= item["bucket"] < bucket_count:
            timeline[item["bucket"]]["connections"] = item["n"]

    def top(column, kind):
        return query(f"SELECT {column} name, COUNT(*) n FROM events "
                     "WHERE kind=? AND time>=? GROUP BY 1 ORDER BY 2 DESC LIMIT 8",
                     kind, coverage_start)

    summary = query(
        "SELECT COUNT(*) connections, COUNT(DISTINCT ip) sources FROM events "
        "WHERE kind='connect' AND time>=?", coverage_start)[0]
    summary["logins"] = query(
        "SELECT COUNT(*) n FROM events WHERE kind='login' AND time>=?",
        coverage_start)[0]["n"]
    summary["commands"] = query(
        "SELECT COUNT(*) n FROM events WHERE kind='command' AND time>=?",
        coverage_start)[0]["n"]
    return web.json_response({
        "totals": {"active now": len(active),
                   "sessions": query("SELECT COUNT(*) n FROM sessions")[0]["n"],
                   "unique IPs": query("SELECT COUNT(DISTINCT ip) n FROM sessions")[0]["n"]},
        "period": period,
        "summary": summary,
        "timeline": timeline,
        "coverage": {"start": coverage_start, "requested_start": requested_start,
                     "retention_days": cfg["retention_days"]},
        "top": {"IPs": top("ip", "connect"), "Usernames": top("username", "login"),
                "Passwords": top("data", "login"), "Commands": top("data", "command")},
        "sessions": session_rows("", [], 8, 0),
        "recent": query("SELECT * FROM events ORDER BY id DESC LIMIT 100"),
    })


SESSION_SELECT = (
    "SELECT s.*, "
    "(SELECT COUNT(*) FROM events e WHERE e.session=s.id AND e.kind='login') logins, "
    "(SELECT COUNT(*) FROM events e WHERE e.session=s.id AND e.kind='command') commands "
    "FROM sessions s")


def session_rows(where, args, limit, offset):
    return query(f"{SESSION_SELECT} {where} ORDER BY s.id DESC LIMIT ? OFFSET ?", *args, limit, offset)


async def sessions(request):
    try:
        limit = min(max(int(request.query.get("limit", 25)), 1), 200)
        offset = max(int(request.query.get("offset", 0)), 0)
    except ValueError:
        raise web.HTTPBadRequest(text="limit and offset must be numbers")
    clauses, args = [], []
    if ip := request.query.get("ip", "").strip():
        clauses.append("s.ip LIKE ?")
        args.append(f"%{ip}%")
    if request.query.get("commands") == "1":
        clauses.append("EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='command')")
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    total = query(f"SELECT COUNT(*) n FROM sessions s {where}", *args)[0]["n"]
    return web.json_response({"total": total, "limit": limit, "offset": offset,
                              "sessions": session_rows(where, args, limit, offset)})


async def session(request):
    sid = int(request.match_info["id"])
    rows = query(f"{SESSION_SELECT} WHERE s.id=?", sid)
    if not rows:
        raise web.HTTPNotFound(text="Session not found")
    return web.json_response({
        "session": rows[0] | {"active": sid in active},
        "events": query("SELECT * FROM events WHERE session=? ORDER BY id LIMIT 500", sid)})


async def get_settings(request):
    return web.json_response(cfg)


def supported_algs():
    from asyncssh import encryption, kex, mac
    def names(algs):
        texts = [a.decode() if isinstance(a, bytes) else a for a in algs]
        return [a for a in texts if not a.startswith(("gss-", "sk-"))]
    return {"kex_algs": names(kex.get_kex_algs()), "encryption_algs": names(encryption.get_encryption_algs()),
            "mac_algs": names(mac.get_mac_algs())}


def validate(new):
    algs = supported_algs()
    for key, value in new.items():
        if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
            raise web.HTTPBadRequest(text=f"Wrong name or type: {key}")
        limit = LIMITS.get(key)
        if isinstance(value, bool) or key == "commands":
            pass
        elif isinstance(value, int):
            if not limit[0] <= value <= limit[1]:
                raise web.HTTPBadRequest(text=f"{key} must be between {limit[0]} and {limit[1]}")
        elif isinstance(value, str):
            if isinstance(limit, tuple) and value not in limit:
                raise web.HTTPBadRequest(text=f"{key} must be one of: {', '.join(limit)}")
            if isinstance(limit, int) and len(value) > limit:
                raise web.HTTPBadRequest(text=f"{key} is longer than {limit} characters")
        elif isinstance(value, list):
            if not all(isinstance(v, str) and 0 < len(v) <= 256 for v in value) or len(value) > 1000:
                raise web.HTTPBadRequest(text=f"{key} must be a list of short, non-empty text items")
            if key in algs and not set(value) <= set(algs[key]):
                raise web.HTTPBadRequest(text=f"{key} contains an unsupported algorithm")
    if "hostname" in new and not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?", new["hostname"]):
        raise web.HTTPBadRequest(text="hostname may only use letters, digits, dots and hyphens")
    if "banner" in new:
        new["banner"] = new["banner"].removeprefix("SSH-2.0-")
        if not re.fullmatch(r"[\x21-\x7e]+( [\x20-\x7e]+)?", new["banner"]):
            raise web.HTTPBadRequest(text="banner must be printable text without a leading space")
    if "kernel" in new and not re.fullmatch(r"[\x21-\x7e]+", new["kernel"]):
        raise web.HTTPBadRequest(text="kernel must not contain spaces")
    if new.get("ssh_port") == 8080:
        raise web.HTTPBadRequest(text="ssh_port clashes with the dashboard port")
    if not all(isinstance(v, str) and len(v) <= 4096 for v in new.get("commands", {}).values()):
        raise web.HTTPBadRequest(text="Command outputs must be text")
    merged = cfg | new
    if merged["accept_after"] > merged["accept_after_max"] and "accept_after_max" in new:
        raise web.HTTPBadRequest(text="accept_after_max must not be below accept_after")


def host_key_file(kind=None):
    algorithm, name = HOST_KEYS[kind or cfg["host_key_type"]]
    path = BASE / name
    if not path.exists():
        asyncssh.generate_private_key(algorithm).write_private_key(path)
        path.chmod(0o600)
    return path


async def start_ssh():
    global ssh_server
    if ssh_server:
        ssh_server.close()
        await asyncio.sleep(0)
        ssh_server = None
    options = {k: cfg[k] for k in ("kex_algs", "encryption_algs", "mac_algs") if cfg[k]}
    ssh_server = await asyncssh.create_server(
        SSH, "0.0.0.0", cfg["ssh_port"], server_host_keys=[str(host_key_file())], process_factory=shell,
        server_version=cfg["banner"], login_timeout=cfg["login_timeout"], **options)


async def restart_ssh(previous):
    try:
        await start_ssh()
    except (OSError, asyncssh.Error, ValueError) as exc:
        cfg.clear()
        cfg.update(previous)
        try:
            await start_ssh()
        except Exception as again:
            print(f"SSH listener is down: {again}", flush=True)
        raise web.HTTPBadRequest(text=f"Could not restart the SSH listener: {exc}")


def require_json(request):
    if request.content_type != "application/json":  # blocks cross-site form posts
        raise web.HTTPUnsupportedMediaType()


async def save_settings(request):
    require_json(request)
    new = await request.json()
    if not isinstance(new, dict):
        raise web.HTTPBadRequest(text="Expected an object")
    validate(new)
    previous = dict(cfg)
    cfg.update(new)
    if any(cfg[k] != previous[k] for k in RESTART_KEYS):
        await restart_ssh(previous)
    with db:
        db.executemany("REPLACE INTO settings VALUES(?,?)", [(k, json.dumps(v)) for k, v in new.items()])
    return web.json_response(cfg)


async def server_info(request):
    key = asyncssh.read_private_key(host_key_file()).convert_to_public()
    return web.json_response({
        "listening": ssh_server is not None, "port": cfg["ssh_port"],
        "host_key": {"type": cfg["host_key_type"], "algorithm": key.algorithm.decode(),
                     "fingerprint": key.get_fingerprint()},
        "supported": supported_algs(),
        "active": {"sessions": len(active), "ips": len(active_by_ip)}})


async def regenerate_key(request):
    require_json(request)
    path = host_key_file()
    path.unlink()
    previous = dict(cfg)
    await restart_ssh(previous)
    return await server_info(request)


async def live(request):
    if request.headers.get("Origin", "").split("//")[-1] != request.host:
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=30)
    await ws.prepare(request)
    sockets.add(ws)
    try:
        async for _ in ws:
            pass
    finally:
        sockets.discard(ws)
    return ws


async def prune():
    while True:
        cutoff = time.time() - cfg["retention_days"] * 86400
        with db:
            db.execute("DELETE FROM events WHERE time<?", (cutoff,))
            db.execute("DELETE FROM sessions WHERE started<?", (cutoff,))
        await asyncio.sleep(3600)


async def main():
    if not PASSWORD:
        raise SystemExit("Set ADMIN_PASSWORD first")
    await start_ssh()
    app = web.Application(middlewares=[auth])
    app.add_routes([web.get("/", index), web.get("/palette.css", palette), web.get("/api/stats", stats), web.get("/api/live", live),
                    web.get("/api/sessions", sessions), web.get(r"/api/sessions/{id:\d+}", session),
                    web.get("/api/settings", get_settings), web.post("/api/settings", save_settings),
                    web.get("/api/server", server_info), web.post("/api/server/regenerate-key", regenerate_key)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8080).start()
    print(f"SSH on :{cfg['ssh_port']}, dashboard on http://127.0.0.1:8080", flush=True)
    await prune()


if __name__ == "__main__":
    asyncio.run(main())