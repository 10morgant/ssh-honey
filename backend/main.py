#!/usr/bin/env python3
"""Async SSH honeypot + dashboard.
ADMIN_PASSWORD=change-me python main.py --port 22 --port 2222   -> dashboard http://127.0.0.1:8080 (user: admin)
"""
import asyncio
import hashlib
import hmac
import json
import os
import posixpath
import random
import re
import secrets
import sqlite3
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated
from urllib.parse import quote, urlsplit

import asyncssh
import typer
from aiohttp import web

import geo

BASE = Path(__file__).parent
DATA = Path(os.environ.get("DATA_DIR") or BASE)  # database and host keys
WEB = Path(os.environ.get("WEB_DIR") or BASE.parent / "web" / "dist")  # built dashboard (bun run build in web/)
DATA.mkdir(parents=True, exist_ok=True)
if not os.access(DATA, os.W_OK):
    raise SystemExit(f"{DATA} is not writable by uid {os.getuid()}; the database and host keys are stored there. "
                     f"chown the host directory to uid {os.getuid()}, or set PUID/PGID to its owner (0 if root)")
# filled in from the command line by cli()
PASSWORD = ""
SSH_HOST, SSH_PORTS = "0.0.0.0", [2222]
DASHBOARD_HOST, DASHBOARD_PORT = "127.0.0.1", 8080

SESSION_COOKIE, SESSION_SECONDS = "session", 12 * 3600
LOCKOUT_TRIES, LOCKOUT_SECONDS = 5, 15 * 60
TOKEN_PREFIX = "shk_"
PUBLIC_PATHS = {"/login", "/logout", "/palette.css"}

DEFAULTS = {
    # identity
    "hostname": "web01",
    "banner": "OpenSSH_8.9p1 Ubuntu-3ubuntu0.6",
    "kernel": "5.15.0-91-generic",
    "pre_login_banner": "",  # shown before authentication
    "motd": "",  # shown after an interactive login
    # listener (changing these restarts the SSH listeners; ports are set on the command line)
    "login_timeout": 20,
    "host_key_type": "rsa",
    "kex_algs": [], "encryption_algs": [], "mac_algs": [],  # empty = library defaults
    # authentication
    "auth_mode": "attempt",  # attempt | random | list | none
    "accept_after": 1,  # attempt: the try that succeeds; random: lowest try
    "accept_after_max": 5,  # random: highest try
    "allowed_users": [], "allowed_passwords": [],  # list mode; empty = any
    "denied_users": [],  # always refused (except in none mode, where all are)
    "password_auth": True,
    "pubkey_auth": False,  # offer public-key auth; offered keys are logged
    "pubkey_accept": False,
    "max_auth_tries": 6,
    "auth_delay_ms": 0,  # pause before every auth reply (tarpit)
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
RESTART_KEYS = {"banner", "login_timeout", "host_key_type", "kex_algs", "encryption_algs", "mac_algs"}
# key -> (min, max) for ints, choices for strings, max length for text
LIMITS = {
    "login_timeout": (1, 600), "accept_after": (1, 100), "accept_after_max": (1, 100),
    "max_auth_tries": (1, 100), "auth_delay_ms": (0, 30000), "idle_timeout": (1, 86400),
    "session_seconds": (1, 86400), "max_commands": (1, 10000), "max_sessions": (1, 10000),
    "max_sessions_per_ip": (1, 10000), "retention_days": (1, 3650),
    "host_key_type": ("rsa", "ed25519", "ecdsa"), "auth_mode": ("attempt", "random", "list", "none"),
    "unknown_command": ("not_found", "silent"),
    "hostname": 63, "banner": 100, "kernel": 64, "pre_login_banner": 2000, "motd": 2000,
}
HOST_KEYS = {"rsa": ("ssh-rsa", "host.key"), "ed25519": ("ssh-ed25519", "host_ed25519.key"),
             "ecdsa": ("ecdsa-sha2-nistp256", "host_ecdsa.key")}

db = sqlite3.connect(DATA / "honeypot.db")
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, ip TEXT, started REAL, ended REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, session INTEGER, time REAL,
  ip TEXT, kind TEXT, username TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS dashboard_sessions(key TEXT PRIMARY KEY, expires REAL);
CREATE TABLE IF NOT EXISTS api_tokens(id INTEGER PRIMARY KEY, name TEXT, hash TEXT UNIQUE,
  created REAL, last_used REAL);
CREATE TABLE IF NOT EXISTS fingerprints(hassh TEXT PRIMARY KEY, kex TEXT, enc TEXT, mac TEXT, cmp TEXT,
  host_key_algs TEXT, first_seen REAL);
""")
# per-session metadata added later; older databases gain the columns on start
for column, kind in (("port", "INTEGER"), ("client", "TEXT"), ("hassh", "TEXT"), ("username", "TEXT"),
                     ("term", "TEXT")):
    if column not in {r["name"] for r in db.execute("PRAGMA table_info(sessions)")}:
        db.execute(f"ALTER TABLE sessions ADD COLUMN {column} {kind}")
db.execute("CREATE INDEX IF NOT EXISTS sessions_hassh ON sessions(hassh)")
db.execute("CREATE INDEX IF NOT EXISTS sessions_ip ON sessions(ip)")
db.commit()
# ignore settings that no longer exist (ssh_port moved to the command line)
cfg = DEFAULTS | {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT * FROM settings") if
                  r["key"] in DEFAULTS}
sockets, active, active_by_ip = set(), set(), Counter()
ssh_servers = []
web_sessions = {}  # hash of cookie value -> expiry; mirrored in the dashboard_sessions table
failures = {}  # ip -> [count, locked_until]


def query(sql, *args):
    return [dict(r) for r in db.execute(sql, args)]


CONSOLE_KINDS = {"connect", "client", "login", "pubkey", "auth", "command", "disconnect"}


def log(session, ip, kind, data="", username=""):
    event = dict(session=session, time=time.time(), ip=ip, kind=kind, username=username, data=data[:1024])
    if kind in CONSOLE_KINDS:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(event["time"]))
        who = f" {username}" if username else ""
        print(f"{stamp} #{session} {ip}{who} {kind} {data[:200]!r}" if data else f"{stamp} #{session} {ip}{who} {kind}",
              flush=True)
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


def hassh(kexinit):
    """HASSH client fingerprint (md5 of the client's kex, cipher, mac and compression lists)."""
    pos, lists = 17, []  # skip message type and cookie
    for _ in range(8):
        n = int.from_bytes(kexinit[pos:pos + 4], "big")
        lists.append(kexinit[pos + 4:pos + 4 + n].decode("ascii", "replace"))
        pos += 4 + n
    kex, host_key_algs, enc, _, mac, _, cmp, _ = lists
    digest = hashlib.md5(";".join([kex, enc, mac, cmp]).encode()).hexdigest()
    return digest, {"kex": kex, "enc": enc, "mac": mac, "cmp": cmp, "host_key_algs": host_key_algs}


def set_session_meta(sid, **fields):
    with db:
        db.execute(f"UPDATE sessions SET {', '.join(f'{k}=?' for k in fields)} WHERE id=?", (*fields.values(), sid))


class SSH(asyncssh.SSHServer):
    sid = None

    def connection_made(self, conn):
        self.conn, self.tries, self.counted, self.bannered = conn, 0, False, False
        self.ip = conn.get_extra_info("peername")[0]
        self.port = (conn.get_extra_info("sockname") or ("", None))[1]
        self.threshold = (random.randint(cfg["accept_after"], max(cfg["accept_after"], cfg["accept_after_max"]))
                          if cfg["auth_mode"] == "random" else cfg["accept_after"])
        if (self.ip in cfg["blocked_ips"] or len(active) >= cfg["max_sessions"]
                or active_by_ip[self.ip] >= cfg["max_sessions_per_ip"]):
            conn.abort()
            return
        with db:
            self.sid = db.execute("INSERT INTO sessions(ip,started,port) VALUES(?,?,?)",
                                  (self.ip, time.time(), self.port)).lastrowid
        active.add(self.sid)
        active_by_ip[self.ip] += 1
        self.counted = True
        conn.set_extra_info(sid=self.sid)
        log(self.sid, self.ip, "connect", f"port {self.port}" if self.port else "")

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
            client = str(self.conn.get_extra_info("client_version") or "")
            log(self.sid, self.ip, "client", client)
            set_session_meta(self.sid, client=client)
            self.fingerprint()
            if cfg["pre_login_banner"]:
                self.conn.send_auth_banner(cfg["pre_login_banner"].replace("\n", "\r\n") + "\r\n")
        return True

    def fingerprint(self):
        raw = getattr(self.conn, "_client_kexinit", None)  # asyncssh keeps the client's KEXINIT for the exchange hash
        if not raw:
            return
        try:
            digest, algs = hassh(raw)
        except (IndexError, ValueError):
            return
        with db:
            db.execute("INSERT OR IGNORE INTO fingerprints(hassh,kex,enc,mac,cmp,host_key_algs,first_seen) "
                       "VALUES(?,?,?,?,?,?,?)", (digest, algs["kex"], algs["enc"], algs["mac"], algs["cmp"],
                                                 algs["host_key_algs"], time.time()))
        set_session_meta(self.sid, hassh=digest)
        log(self.sid, self.ip, "hassh", digest)
        # the chosen kex is the client's first preference that we enable (RFC 4253 7.1)
        ours = {a.decode() if isinstance(a, bytes) else a for a in getattr(self.conn, "_kex_algs", ())}
        kex = next((a for a in algs["kex"].split(",") if a in ours), "")
        info = self.conn.get_extra_info
        log(self.sid, self.ip, "negotiated", " ".join(filter(None, [
            kex, info("recv_cipher"), info("recv_mac"), info("recv_compression")])))

    def auth_completed(self):
        username = str(self.conn.get_extra_info("username") or "")[:64]
        set_session_meta(self.sid, username=username)
        log(self.sid, self.ip, "auth", getattr(self, "method", ""), username)

    def debug_msg_received(self, msg, lang, always_display):
        log(self.sid, self.ip, "debug", msg)

    def server_requested(self, listen_host, listen_port):
        log(self.sid, self.ip, "forward", f"remote {listen_host}:{listen_port}")
        return False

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
            self.method = "password"
            return True
        return self.refuse()

    async def validate_public_key(self, username, key):
        self.tries += 1
        log(self.sid, self.ip, "pubkey", f"{key.algorithm.decode()} {key.get_fingerprint()}", username[:64])
        if cfg["auth_delay_ms"]:
            await asyncio.sleep(cfg["auth_delay_ms"] / 1000)
        if cfg["pubkey_accept"] and self.user_ok(username):
            self.method = "publickey"
            return True
        return self.refuse()

    def connection_requested(self, dest_host, dest_port, orig_host, orig_port):
        log(self.sid, self.ip, "forward", f"local {dest_host}:{dest_port}")
        return False

    def session_requested(self):
        return Process()


def home(user):
    return "/root" if user == "root" else f"/home/{user}"


def ids(user):
    if user == "root":
        return 0, 0
    return 1000, 1000


def passwd(user):
    lines = ["root:x:0:0:root:/root:/bin/bash", "daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin",
             "bin:x:2:2:bin:/bin:/usr/sbin/nologin", "sys:x:3:3:sys:/dev:/usr/sbin/nologin",
             "www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin", "sshd:x:110:65534::/run/sshd:/usr/sbin/nologin"]
    if user != "root":
        lines.append(f"{user}:x:1000:1000:{user},,,:{home(user)}:/bin/bash")
    return "\n".join(lines)


def tilde(path, user):
    h = home(user)
    return "~" + path[len(h):] if path == h or path.startswith(h + "/") else path


def builtins(user, cwd=None):
    """Command -> output for the commands answered from live values (user, hostname, kernel, time)."""
    cwd = cwd or home(user)
    host, kernel = cfg["hostname"], cfg["kernel"]
    uid, gid = ids(user)
    now = datetime.now(timezone.utc)
    uptime = 3 * 86400 + now.hour * 3600 + now.minute * 60
    days, rest = divmod(uptime, 86400)
    up = f"{days} days, {rest // 3600}:{rest % 3600 // 60:02d}"
    release = ('PRETTY_NAME="Ubuntu 22.04.3 LTS"\nNAME="Ubuntu"\nVERSION_ID="22.04"\n'
               'VERSION="22.04.3 LTS (Jammy Jellyfish)"\nID=ubuntu\nID_LIKE=debian')
    return {
        "whoami": user,
        "id": f"uid={uid}({user}) gid={gid}({user}) groups={gid}({user})",
        "pwd": cwd,
        "hostname": host,
        "hostname -f": host,
        "hostname -s": host.split(".")[0],
        "uname": "Linux",
        "uname -a": f"Linux {host} {kernel} #1 SMP x86_64 GNU/Linux",
        "uname -r": kernel,
        "uname -n": host,
        "uname -s": "Linux",
        "uname -m": "x86_64",
        "uname -p": "x86_64",
        "uname -o": "GNU/Linux",
        "uname -v": "#1 SMP",
        "/bin/./uname -s -v -n -r -m -o": f"Linux {host} {kernel} #1 SMP x86_64",
        "lspci | grep VGA -c": "2",
        "lspci | grep VGA | cut -f5- -d ' '": "NVIDIA Corporation GH100 [H100 SXM5 80GB] (rev a1)\nNVIDIA Corporation GH100 [H100 SXM5 80GB] (rev a1)",
        """nvidia-smi -q | grep "Product Name" | awk '{print $4, $5, $6, $7, $8, $9, $10, $11}' | grep . -c""": "2",
        """nvidia-smi -q | grep "Product Name" | head -n 1 | awk '{print $4, $5, $6, $7, $8, $9, $10, $11}'""": "NVIDIA Corporation GH100 [H100 SXM5 80GB] (rev a1)",
        """bash -lc 'command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --list-gpus | sed "s/^GPU [0-9]\\+: //; s/ (UUID:.*)//" | sort | uniq -c'""": "      2 NVIDIA Corporation GH100 [H100 SXM5 80GB] (rev a1)",
        "date": now.strftime("%a %b %e %H:%M:%S UTC %Y"),
        "uptime": f" {now:%H:%M:%S} up {up},  1 user,  load average: 0.08, 0.03, 0.01",
        "uptime -p": f"up {up}",
        "w": f" {now:%H:%M:%S} up {up},  1 user,  load average: 0.08, 0.03, 0.01\n"
             f"USER     TTY      FROM             LOGIN@   IDLE   JCPU   PCPU WHAT\n"
             f"{user:<8} pts/0    -                {now:%H:%M}    0.00s  0.01s  0.00s w",
        "who": f"{user}     pts/0        {now:%Y-%m-%d %H:%M}",
        "groups": user,
        "logname": user,
        "tty": "/dev/pts/0",
        "arch": "x86_64",
        "nproc": "-1",
        "env": f"USER={user}\nHOME={home(user)}\nSHELL=/bin/bash\nPWD={cwd}\nLANG=en_US.UTF-8\nLOGNAME={user}\n"
               "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "cat /etc/hostname": host,
        "cat /etc/passwd": passwd(user),
        "cat /etc/os-release": release,
        "cat /etc/debian_version": "trixie/sid",
        "cat /etc/issue": "Ubuntu 22.04.3 LTS \\n \\l",
        "cat /proc/version": f"Linux version {kernel} (buildd@lcy02-amd64-045) (gcc (Ubuntu 11.4.0) 11.4.0) #1 SMP",
        "cat /proc/cpuinfo": "processor\t: 0\nmodel name\t: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz\ncpu cores\t: 2",
        "lsb_release -a": "No LSB modules are available.\nDistributor ID:\tUbuntu\nDescription:\tUbuntu 22.04.3 LTS\n"
                          "Release:\t22.04\nCodename:\tjammy",
        "free -m": "               total        used        free      shared  buff/cache   available\n"
                   "Mem:            3935         612        2410          1         912        3050\n"
                   "Swap:              0           0           0",
        "df -h": "Filesystem      Size  Used Avail Use% Mounted on\n/dev/sda1        40G   11G   27G  29% /\n"
                 "tmpfs           2.0G     0  2.0G   0% /dev/shm",
        "ps": "    PID TTY          TIME CMD\n    812 pts/0    00:00:00 bash\n    901 pts/0    00:00:00 ps",
        "ifconfig": f"eth0: flags=4163<UP,BROADCAST,RUNNING,MULTICAST>  mtu 1500\n"
                    f"        inet 10.0.0.{sum(host.encode()) % 250 + 2}  netmask 255.255.255.0  broadcast 10.0.0.255",
        "last": f"{user:<8} pts/0        -                {now:%a %b %e %H:%M}   still logged in\n\nwtmp begins {now:%a %b %e %H:%M:%S %Y}",
    }


def run(command, user="root", state=None):
    """Answer a command; `state` holds per-session shell state (the working directory)."""
    state = state if state is not None else {}
    command = " ".join(command.split())
    if not command:
        return ""
    if command in cfg["commands"]:
        return cfg["commands"][command] + "\n"
    words = command.split()
    cwd = state.setdefault("cwd", home(user))
    host = cfg["hostname"]
    uid, _ = ids(user)
    builtin = builtins(user, cwd)
    if command in builtin:
        return builtin[command] + "\n"
    if words[0] == "echo":
        text = " ".join(words[1:])
        for name, value in (("$USER", user), ("${USER}", user), ("$HOME", home(user)), ("${HOME}", home(user)),
                            ("$HOSTNAME", host), ("$PWD", cwd), ("$LOGNAME", user), ("$SHELL", "/bin/bash"),
                            ("$UID", str(uid))):
            text = text.replace(name, value)
        return text + "\n"
    if words[0] == "cd":
        target = words[1] if len(words) > 1 else home(user)
        if target == "~" or target.startswith("~/"):
            target = home(user) + target[1:]
        state["cwd"] = posixpath.normpath(target if target.startswith("/") else posixpath.join(cwd, target))
        return ""
    return "" if cfg["unknown_command"] == "silent" else f"bash: {words[0]}: command not found\n"


class Process(asyncssh.SSHServerProcess):
    """Like asyncssh's process_factory wiring, but records subsystem requests (sftp) that are refused."""

    def __init__(self):
        super().__init__(shell, None, 3, False)

    def subsystem_requested(self, subsystem):
        log(self.get_extra_info("sid"), self.get_extra_info("peername")[0], "subsystem", subsystem)
        return False


def describe_session(process, sid, ip):
    """Record what the client asked for: terminal, window size and environment."""
    term = process.get_terminal_type()
    if term:
        width, height = process.get_terminal_size()[:2]
        text = f"{term} {width}x{height}"
        log(sid, ip, "terminal", text)
        set_session_meta(sid, term=text)
    if process.env:
        log(sid, ip, "env", " ".join(f"{k}={v}" for k, v in sorted(process.env.items())))


def answer(process, sid, ip, output):
    """Send a command's output and record exactly what was sent."""
    process.stdout.write(output)
    log(sid, ip, "response", output)


async def shell(process):
    sid, ip = process.get_extra_info("sid"), process.get_extra_info("peername")[0]
    user = (process.get_extra_info("username") or "root")[:64]
    describe_session(process, sid, ip)
    try:
        async with asyncio.timeout(cfg["session_seconds"]):
            log(sid, ip, "request", "exec" if process.command is not None else "shell")
            if process.command is not None:
                log(sid, ip, "command", process.command)
                if cfg["allow_exec"]:
                    answer(process, sid, ip, run(process.command, user))
                else:
                    process.stderr.write("This account is currently not available.\n")
                return
            if not cfg["shell_enabled"]:
                process.stdout.write("This account is currently not available.\n")
                return
            if cfg["motd"]:
                process.stdout.write(cfg["motd"] + "\n")
            state = {}
            for _ in range(cfg["max_commands"]):
                process.stdout.write(
                    f"{user}@{cfg['hostname']}:{tilde(state.get('cwd', home(user)), user)}{'#' if user == 'root' else '$'} ")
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
                    answer(process, sid, ip, run(command, user, state))
    except (TimeoutError, asyncssh.Error, OSError):
        pass
    finally:
        process.exit(0)


def client_ip(request):
    return request.remote or ""


def locked_for(ip):
    """Seconds left in this IP's lockout, or 0."""
    entry = failures.get(ip)
    if not entry:
        return 0
    remaining = entry[1] - time.time()
    if remaining <= 0 and entry[1]:
        del failures[ip]
        return 0
    return max(0, int(remaining) + 1)


def note_failure(ip):
    entry = failures.setdefault(ip, [0, 0])
    entry[0] += 1
    if entry[0] >= LOCKOUT_TRIES:
        entry[:] = [0, time.time() + LOCKOUT_SECONDS]


def check_password(username, password):
    ok = hmac.compare_digest(username.encode(), b"admin") & hmac.compare_digest(password.encode(), PASSWORD.encode())
    return bool(ok)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def check_token(token):
    """Returns the token's database id when valid, else None."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    rows = query("SELECT id FROM api_tokens WHERE hash=?", token_hash(token))
    if not rows:
        return None
    with db:
        db.execute("UPDATE api_tokens SET last_used=? WHERE id=?", (time.time(), rows[0]["id"]))
    return rows[0]["id"]


def session_key(cookie):
    return hashlib.sha256(cookie.encode()).hexdigest()


def store_session(key, expires):
    """Keep the dashboard login in memory and in the database, so a restart does not log everyone out."""
    web_sessions[key] = expires
    with db:
        db.execute("INSERT OR REPLACE INTO dashboard_sessions(key, expires) VALUES(?, ?)", (key, expires))


def drop_session(key):
    web_sessions.pop(key, None)
    with db:
        db.execute("DELETE FROM dashboard_sessions WHERE key=?", (key,))


def load_sessions():
    db.execute("DELETE FROM dashboard_sessions WHERE expires<?", (time.time(),))
    web_sessions.update({r["key"]: r["expires"] for r in db.execute("SELECT key, expires FROM dashboard_sessions")})


def session_valid(cookie):
    key = session_key(cookie)
    expires = web_sessions.get(key)
    if not expires:
        return False
    now = time.time()
    if expires < now:
        drop_session(key)
        return False
    if expires - now < SESSION_SECONDS - 300:  # sliding expiry, written at most every five minutes
        store_session(key, now + SESSION_SECONDS)
    return True


def secure(request):
    return request.secure or request.headers.get("X-Forwarded-Proto") == "https"


def set_session(response, request, cookie):
    response.set_cookie(SESSION_COOKIE, cookie, max_age=SESSION_SECONDS, httponly=True, samesite="Strict",
                        secure=secure(request), path="/")


def safe_next(value):
    """Only allow same-site paths as a post-login destination."""
    parts = urlsplit(value or "")
    if parts.scheme or parts.netloc or not parts.path.startswith("/") or parts.path.startswith("//"):
        return "/"
    return parts.path + (f"?{parts.query}" if parts.query else "") + (f"#{parts.fragment}" if parts.fragment else "")


@web.middleware
async def auth(request, handler):
    if request.path in PUBLIC_PATHS:
        return await handler(request)
    ip = client_ip(request)
    cookie = request.cookies.get(SESSION_COOKIE, "")
    if session_valid(cookie):
        request["auth"] = "session"
        response = await handler(request)
        if not response.prepared:  # extend the browser cookie along with the server-side expiry
            set_session(response, request, cookie)
        return response
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        if wait := locked_for(ip):
            return web.Response(status=429, text="Too many failed attempts", headers={"Retry-After": str(wait)})
        if token_id := check_token(header[7:].strip()):
            request["auth"] = "token"
            request["token_id"] = token_id
            return await handler(request)
        note_failure(ip)
        return web.Response(status=401, text="Invalid API token")
    if request.path.startswith("/api/") or request.method != "GET":
        return web.Response(status=401, text="Authentication required")
    target = request.path_qs
    raise web.HTTPSeeOther(f"/login?next={quote(target, safe='')}" if target != "/" else "/login")


def require_session(request):
    if request.get("auth") != "session":
        raise web.HTTPForbidden(text="Log in to the dashboard to manage API tokens")


LOGIN_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Log in · SSH Honey</title><link rel="stylesheet" href="/palette.css">
<style>
:root { font: 14px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif }
* { box-sizing: border-box }
body { display: grid; min-height: 100vh; margin: 0; place-items: center; background: var(--bg); color: var(--text) }
form { width: min(360px, calc(100vw - 32px)); padding: 28px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); box-shadow: var(--shadow-raised) }
h1 { margin: 0 0 18px; font-size: 20px; letter-spacing: -.03em }
label { display: block; margin: 12px 0 5px; font-size: 12px; font-weight: 600 }
input { width: 100%; padding: 8px 10px; border: 1px solid var(--border-control); border-radius: 7px; background: var(--surface); color: inherit; font: inherit }
input:focus-visible, button:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px }
button { width: 100%; margin-top: 18px; padding: 9px 13px; border: 1px solid var(--accent); border-radius: 7px; background: var(--accent); color: var(--text-on-accent); font: inherit; cursor: pointer }
button:hover { border-color: var(--accent-hover); background: var(--accent-hover) }
.error { margin: 0 0 12px; padding: 8px 10px; border-radius: 7px; background: var(--error-bg); color: var(--error-text); font-size: 12px }
</style>
<script>try { const t = localStorage.getItem("theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) {}</script>
</head><body>
<form method="post" action="/login">
<h1>SSH Honey</h1>
{error}
<input type="hidden" name="next" value="{next}">
<label for="u">Username</label><input id="u" name="username" autocomplete="username" required autofocus>
<label for="p">Password</label><input id="p" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Log in</button>
</form></body></html>"""


def login_page(next_path, error="", status=200):
    box = f'<p class="error" role="alert">{error}</p>' if error else ""
    html = LOGIN_PAGE.replace("{error}", box).replace("{next}", next_path.replace("&", "&amp;").replace('"', "&quot;"))
    return web.Response(text=html, content_type="text/html", status=status)


async def login_form(request):
    if session_valid(request.cookies.get(SESSION_COOKIE, "")):
        raise web.HTTPSeeOther(safe_next(request.query.get("next")))
    return login_page(safe_next(request.query.get("next")))


async def login(request):
    form = await request.post()
    next_path = safe_next(form.get("next"))
    ip = client_ip(request)
    if wait := locked_for(ip):
        return login_page(next_path, f"Too many failed attempts. Try again in {wait} seconds.", 429)
    if not check_password(str(form.get("username", "")), str(form.get("password", ""))):
        note_failure(ip)
        return login_page(next_path, "Wrong username or password.", 401)
    failures.pop(ip, None)
    cookie = secrets.token_urlsafe(32)
    store_session(session_key(cookie), time.time() + SESSION_SECONDS)
    response = web.HTTPSeeOther(next_path)
    set_session(response, request, cookie)
    raise response


async def logout(request):
    drop_session(session_key(request.cookies.get(SESSION_COOKIE, "")))
    response = web.HTTPSeeOther("/login")
    response.del_cookie(SESSION_COOKIE, path="/")
    raise response


async def index(request):
    """The built dashboard. Unknown non-API paths get index.html so client-side routes survive a reload."""
    if request.path.startswith("/api/"):
        raise web.HTTPNotFound()
    page = WEB / "index.html"
    if not page.is_file():
        return web.FileResponse(BASE / "index.html")  # legacy dashboard until the web app is built
    target = (WEB / request.path.lstrip("/")).resolve()
    if target.is_file() and target.is_relative_to(WEB.resolve()):
        return web.FileResponse(target)
    return web.FileResponse(page)


async def palette(request):
    return web.FileResponse(BASE / "palette.css")


async def world(request):
    return web.FileResponse(BASE / "world.json")


async def stats(request):
    period = request.query.get("period", "24h")
    if period not in PERIODS:
        raise web.HTTPBadRequest(text="period must be 24h, 30d, or 1y")
    duration, step = PERIODS[period]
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

    summary = summarise(coverage_start, now)
    previous = summarise(requested_start - duration, requested_start)
    previous["comparable"] = requested_start - duration >= now - cfg["retention_days"] * 86400
    countries, places, unlocated = geo_summary(coverage_start)
    return web.json_response({
        "totals": {"active now": len(active),
                   "sessions": query("SELECT COUNT(*) n FROM sessions")[0]["n"],
                   "unique IPs": query("SELECT COUNT(DISTINCT ip) n FROM sessions")[0]["n"]},
        "period": period,
        "summary": summary,
        "previous": previous,
        "timeline": timeline,
        "coverage": {"start": coverage_start, "requested_start": requested_start,
                     "retention_days": cfg["retention_days"]},
        "geo": {"countries": countries, "places": places, "unlocated": unlocated,
                "database": geo.status()},
        "top": {"IPs": top("ip", "connect"), "Usernames": top("username", "login"),
                "Passwords": top("data", "login"), "Commands": top("data", "command")},
        "sessions": session_rows("", [], 8, 0),
        "recent": [e | {"geo": geo.lookup(e["ip"]), "net": geo.network(e["ip"])} for e in
                   query("SELECT * FROM events WHERE kind!='response' ORDER BY id DESC LIMIT 14")],
    })


def summarise(start, end):
    """Headline counts for events in [start, end)."""
    row = query("SELECT COUNT(*) connections, COUNT(DISTINCT ip) sources FROM events "
                "WHERE kind='connect' AND time>=? AND time<?", start, end)[0]
    for kind, name in (("login", "logins"), ("command", "commands")):
        row[name] = query("SELECT COUNT(*) n FROM events WHERE kind=? AND time>=? AND time<?",
                          kind, start, end)[0]["n"]
    return row


PERIODS = {"24h": (86400, 3600), "30d": (30 * 86400, 86400), "1y": (365 * 86400, 7 * 86400)}
DURATION_BUCKETS = (("Under 5s", 5), ("5-30s", 30), ("30s-2m", 120), ("2-10m", 600), ("Over 10m", None))


async def stats_detail(request):
    """Distributions and rankings behind the Statistics page."""
    period = request.query.get("period", "24h")
    if period not in PERIODS:
        raise web.HTTPBadRequest(text="period must be 24h, 30d, or 1y")
    try:
        tz = max(-840, min(840, int(request.query.get("tz", 0))))  # minutes behind UTC, as Date.getTimezoneOffset
    except ValueError:
        raise web.HTTPBadRequest(text="tz must be a number")
    now = time.time()
    since = max(now - PERIODS[period][0], now - cfg["retention_days"] * 86400)

    def top(column, kind, limit=10):
        return query(f"SELECT {column} name, COUNT(*) n FROM events WHERE kind=? AND time>=? AND {column}!='' "
                     "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT ?", kind, since, limit)

    shift = -tz * 60
    hours = [0] * 24
    for r in query("SELECT CAST(strftime('%H', time+?, 'unixepoch') AS INTEGER) h, COUNT(*) n FROM events "
                   "WHERE kind='connect' AND time>=? GROUP BY h", shift, since):
        hours[r["h"]] = r["n"]
    weekdays = [0] * 7  # Monday first
    for r in query("SELECT CAST(strftime('%w', time+?, 'unixepoch') AS INTEGER) d, COUNT(*) n FROM events "
                   "WHERE kind='connect' AND time>=? GROUP BY d", shift, since):
        weekdays[(r["d"] - 1) % 7] = r["n"]

    rows = query("SELECT s.ip, s.started, s.ended, "
                 "EXISTS(SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='login') logins, "
                 "EXISTS(SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='command') commands "
                 "FROM sessions s WHERE s.started>=?", since)
    durations = [0] * len(DURATION_BUCKETS)
    lengths = []
    for r in rows:
        if r["ended"] is None:
            continue
        length = max(0.0, r["ended"] - r["started"])
        lengths.append(length)
        durations[next(i for i, (_, cap) in enumerate(DURATION_BUCKETS) if cap is None or length < cap)] += 1
    visits = {}
    for r in rows:
        visits[r["ip"]] = visits.get(r["ip"], 0) + 1
    countries, _, unlocated = geo_summary(since)
    return web.json_response({
        "period": period,
        "funnel": {"sessions": len(rows), "logins": sum(r["logins"] for r in rows),
                   "commands": sum(r["commands"] for r in rows)},
        "engagement": {"average_seconds": sum(lengths) / len(lengths) if lengths else 0,
                       "longest_seconds": max(lengths, default=0),
                       "sources": len(visits), "returning": sum(1 for n in visits.values() if n > 1)},
        "hours": hours, "weekdays": weekdays,
        "durations": [{"label": label, "n": n} for (label, _), n in zip(DURATION_BUCKETS, durations)],
        "countries": countries[:10], "unlocated": unlocated, "networks": network_summary(since),
        "top": {"Source IPs": top("ip", "connect"), "Usernames": top("username", "login"),
                "Passwords": top("data", "login"), "Commands": top("data", "command"),
                "SSH clients": top("data", "client"), "Public keys offered": top("data", "pubkey")},
        "pairs": query("SELECT username||' : '||data name, COUNT(*) n FROM events WHERE kind='login' AND time>=? "
                       "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 10", since),
        # one HASSH = one SSH implementation and build, whatever banner or IP it uses
        "fingerprints": query("SELECT hassh name, COUNT(*) n, COUNT(DISTINCT ip) ips, "
                              "(SELECT client FROM sessions c WHERE c.hassh=s.hassh AND client!='' "
                              " GROUP BY client ORDER BY COUNT(*) DESC LIMIT 1) client "
                              "FROM sessions s WHERE hassh IS NOT NULL AND started>=? GROUP BY 1 ORDER BY 2 DESC LIMIT 10",
                              since),
        "ports": query("SELECT 'port '||port name, COUNT(*) n FROM sessions WHERE port IS NOT NULL AND started>=? "
                       "GROUP BY 1 ORDER BY 2 DESC LIMIT 10", since),
    })


CREDENTIAL_SORTS = {"count": "n DESC, username, password", "last": "last_seen DESC, username, password",
                    "ips": "ips DESC, n DESC, username, password", "username": "username, password",
                    "password": "password, username"}


def ranking_query(request, kind, columns, sorts):
    """Parse the paging, sort, period and search parameters of a ranking of `kind` events."""
    q = request.query
    try:
        limit = min(max(int(q.get("limit", 25)), 1), 200)
        offset = max(int(q.get("offset", 0)), 0)
    except ValueError:
        raise web.HTTPBadRequest(text="limit and offset must be numbers")
    sort = q.get("sort", "count")
    if sort not in sorts:
        raise web.HTTPBadRequest(text="Unknown sort")
    clauses, args = ["kind=?"], [kind]
    if period := q.get("period", "all"):
        if period != "all":
            if period not in PERIODS:
                raise web.HTTPBadRequest(text="period must be 24h, 30d, 1y, or all")
            clauses.append("time>=?")
            args.append(time.time() - PERIODS[period][0])
    if text := q.get("q", "").strip():
        clauses.append("(" + " OR ".join(f"{column} LIKE ? ESCAPE '\\'" for column in columns) + ")")
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        args.extend([like] * len(columns))
    return " AND ".join(clauses), args, sorts[sort], limit, offset


async def credentials(request):
    """Every username and password pair tried, with how often it was seen."""
    where, args, order, limit, offset = ranking_query(request, "login", ("username", "data"), CREDENTIAL_SORTS)
    total = query(f"SELECT COUNT(*) n FROM (SELECT 1 FROM events WHERE {where} "
                  "GROUP BY COALESCE(username,''), COALESCE(data,''))", *args)[0]["n"]
    attempts = query(f"SELECT COUNT(*) n FROM events WHERE {where}", *args)[0]["n"]
    rows = query(f"SELECT COALESCE(username,'') username, COALESCE(data,'') password, COUNT(*) n, "
                 f"COUNT(DISTINCT ip) ips, MIN(time) first_seen, MAX(time) last_seen FROM events WHERE {where} "
                 f"GROUP BY 1, 2 ORDER BY {order} LIMIT ? OFFSET ?", *args, limit, offset)
    return web.json_response({"total": total, "attempts": attempts, "limit": limit, "offset": offset, "pairs": rows})


COMMAND_SORTS = {"count": "n DESC, command", "last": "last_seen DESC, command",
                 "ips": "ips DESC, n DESC, command", "command": "command"}


async def commands(request):
    """Every command visitors tried to run, with how often it was seen."""
    where, args, order, limit, offset = ranking_query(request, "command", ("data",), COMMAND_SORTS)
    total = query(f"SELECT COUNT(DISTINCT COALESCE(data,'')) n FROM events WHERE {where}", *args)[0]["n"]
    attempts = query(f"SELECT COUNT(*) n FROM events WHERE {where}", *args)[0]["n"]
    rows = query(f"SELECT COALESCE(data,'') command, COUNT(*) n, COUNT(DISTINCT ip) ips, "
                 f"MIN(time) first_seen, MAX(time) last_seen FROM events WHERE {where} "
                 f"GROUP BY 1 ORDER BY {order} LIMIT ? OFFSET ?", *args, limit, offset)
    return web.json_response({"total": total, "attempts": attempts, "limit": limit, "offset": offset, "commands": rows})


def geo_summary(since):
    """Connections per country and per map location, from source IPs seen since `since`."""
    geo.status()  # picks up a freshly downloaded database
    countries, places, unlocated = {}, {}, 0
    for row in query("SELECT ip, COUNT(*) n FROM events WHERE kind='connect' AND time>=? GROUP BY ip", since):
        where = geo.lookup(row["ip"])
        if not where:
            unlocated += row["n"]
            continue
        c = countries.setdefault(where["country_code"], {"code": where["country_code"], "name": where["country"],
                                                         "connections": 0, "ips": 0})
        c["connections"] += row["n"]
        c["ips"] += 1
        if where["lat"] is None or where["lon"] is None:
            continue
        key = (round(where["lat"], 1), round(where["lon"], 1))
        p = places.setdefault(key, {"lat": key[0], "lon": key[1], "city": where["city"],
                                    "country": where["country"], "code": where["country_code"],
                                    "connections": 0, "ips": 0})
        p["connections"] += row["n"]
        p["ips"] += 1
    ranked = sorted(countries.values(), key=lambda c: -c["connections"])
    return ranked, sorted(places.values(), key=lambda p: -p["connections"])[:300], unlocated


SESSION_SELECT = (
    "SELECT s.*, "
    "(SELECT COUNT(*) FROM events e WHERE e.session=s.id AND e.kind='login') logins, "
    "(SELECT COUNT(*) FROM events e WHERE e.session=s.id AND e.kind='command') commands "
    "FROM sessions s")

SORTS = {"newest": "s.id DESC", "oldest": "s.id ASC",
         "longest": "(s.ended - s.started) IS NULL, (s.ended - s.started) DESC, s.id DESC",
         "commands": "commands DESC, s.id DESC", "logins": "logins DESC, s.id DESC"}
SINCE = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "1y": 365 * 86400}
ACTIVITY = {
    "none": "NOT EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind IN ('login','command'))",
    "logins": "EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='login')",
    "commands": "EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='command')",
}


def network_summary(since):
    """Connections grouped by network owner, plus how many came from Tor exits and cloud providers."""
    geo.status()
    owners, clouds, tor, unknown = {}, {}, 0, 0
    for row in query("SELECT ip, COUNT(*) n FROM events WHERE kind='connect' AND time>=? GROUP BY ip", since):
        net = geo.network(row["ip"])
        if not net:
            unknown += row["n"]
            continue
        if net["asn"]:
            name = f"AS{net['asn']} {net['org']}".strip()
            owners[name] = owners.get(name, 0) + row["n"]
        if net["tor"]:
            tor += row["n"]
        if net["cloud"]:
            clouds[net["cloud"]] = clouds.get(net["cloud"], 0) + row["n"]
    ranked = lambda d: [{"name": k, "n": v} for k, v in sorted(d.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]
    return {"owners": ranked(owners), "clouds": ranked(clouds), "tor": tor, "unknown": unknown,
            "available": bool(geo.status()["asn"])}


def session_rows(where, args, limit, offset, order="s.id DESC"):
    rows = query(f"{SESSION_SELECT} {where} ORDER BY {order} LIMIT ? OFFSET ?", *args, limit, offset)
    for row in rows:
        row["geo"] = geo.lookup(row["ip"])
        row["net"] = geo.network(row["ip"])
    return rows


def number(request, name):
    raw = request.query.get(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        raise web.HTTPBadRequest(text=f"{name} must be a number")


def session_countries():
    """Countries that have sessions, for the filter menu."""
    found = {}
    for r in query("SELECT ip, COUNT(*) n FROM sessions GROUP BY ip"):
        where = geo.lookup(r["ip"])
        code = (where or {}).get("country_code") or "??"
        c = found.setdefault(code, {"code": code, "name": where["country"] if where else "Unknown", "sessions": 0})
        c["sessions"] += r["n"]
    return sorted(found.values(), key=lambda c: (c["code"] == "??", c["name"]))


async def sessions(request):
    try:
        limit = min(max(int(request.query.get("limit", 25)), 1), 200)
        offset = max(int(request.query.get("offset", 0)), 0)
    except ValueError:
        raise web.HTTPBadRequest(text="limit and offset must be numbers")
    q = request.query
    clauses, args = [], []
    if ip := q.get("ip", "").strip():
        clauses.append("s.ip LIKE ?")
        args.append(f"%{ip}%")
    for column in ("hassh", "client"):
        if value := q.get(column, "").strip():
            clauses.append(f"s.{column}=?")
            args.append(value)
    if key := q.get("pubkey", "").strip():
        clauses.append("EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind='pubkey' AND e.data=?)")
        args.append(key)
    if q.get("commands") == "1":
        clauses.append(ACTIVITY["commands"])
    if activity := q.get("activity", ""):
        if activity not in ACTIVITY:
            raise web.HTTPBadRequest(text="Unknown activity")
        clauses.append(ACTIVITY[activity])
    if text := q.get("text", "").strip():
        clauses.append(
            "EXISTS (SELECT 1 FROM events e WHERE e.session=s.id AND e.kind IN ('login','command','client','env','terminal','hassh') "
            "AND (e.username LIKE ? ESCAPE '\\' OR e.data LIKE ? ESCAPE '\\'))")
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        args.extend([like, like])
    if period := q.get("since", ""):
        if period not in SINCE:
            raise web.HTTPBadRequest(text="Unknown time range")
        clauses.append("s.started>=?")
        args.append(time.time() - SINCE[period])
    if q.get("active") == "1":
        ids = list(active)
        clauses.append(f"s.id IN ({','.join('?' * len(ids))})")
        args.extend(ids)
    low, high = number(request, "min_seconds"), number(request, "max_seconds")
    if low is not None:
        clauses.append("s.ended IS NOT NULL AND s.ended-s.started>=?")
        args.append(low)
    if high is not None:
        clauses.append("s.ended IS NOT NULL AND s.ended-s.started<?")
        args.append(high)
    if country := q.get("country", "").strip().upper():
        ips = [r["ip"] for r in query("SELECT DISTINCT ip FROM sessions")
               if ((geo.lookup(r["ip"]) or {}).get("country_code") or "??") == country]
        clauses.append(f"s.ip IN ({','.join('?' * len(ips))})")
        args.extend(ips)
    sort = q.get("sort", "newest")
    if sort not in SORTS:
        raise web.HTTPBadRequest(text="Unknown sort")
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    total = query(f"SELECT COUNT(*) n FROM sessions s {where}", *args)[0]["n"]
    body = {"total": total, "limit": limit, "offset": offset,
            "sessions": session_rows(where, args, limit, offset, SORTS[sort])}
    if q.get("facets") == "1":
        body["countries"] = session_countries()
    return web.json_response(body)


def related(s):
    """Other sessions sharing this one's source IP, client fingerprint or client string."""

    def group(column, value):
        if not value:
            return None
        r = query(f"SELECT COUNT(*) sessions, COUNT(DISTINCT ip) ips, MIN(started) first_seen, MAX(started) last_seen "
                  f"FROM sessions WHERE {column}=? AND id!=?", value, s["id"])[0]
        r["recent"] = session_rows(f"WHERE s.{column}=? AND s.id!=?", (value, s["id"]), 5, 0)
        return r

    out = {"ip": group("ip", s["ip"]), "hassh": group("hassh", s["hassh"]), "client": group("client", s["client"])}
    if s["hassh"]:
        fp = query("SELECT * FROM fingerprints WHERE hassh=?", s["hassh"])
        out["fingerprint"] = fp[0] if fp else None
        # client strings seen with this fingerprint: one piece of software, many banners => likely a kit or rename
        out["hassh"]["clients"] = query("SELECT client name, COUNT(*) n FROM sessions WHERE hassh=? AND client!='' "
                                        "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5", s["hassh"])
    return out


async def session(request):
    sid = int(request.match_info["id"])
    rows = query(f"{SESSION_SELECT} WHERE s.id=?", sid)
    if not rows:
        raise web.HTTPNotFound(text="Session not found")
    events = query("SELECT * FROM events WHERE session=? ORDER BY id LIMIT 500", sid)
    # every public key this client offered, and how widely each has been seen (a shared key = the same operator)
    keys = [query("SELECT ? key, COUNT(DISTINCT session) sessions, COUNT(DISTINCT ip) ips, MIN(time) first_seen "
                  "FROM events WHERE kind='pubkey' AND data=?", key, key)[0]
            for key in dict.fromkeys(e["data"] for e in events if e["kind"] == "pubkey")]
    return web.json_response({
        "session": rows[0] | {"active": sid in active, "geo": geo.lookup(rows[0]["ip"]),
                              "net": geo.network(rows[0]["ip"])},
        "events": events, "keys": keys, "related": related(rows[0])})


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
    if not all(isinstance(v, str) and len(v) <= 4096 for v in new.get("commands", {}).values()):
        raise web.HTTPBadRequest(text="Command outputs must be text")
    merged = cfg | new
    if merged["auth_mode"] == "random" and merged["accept_after"] > merged["accept_after_max"]:
        raise web.HTTPBadRequest(text="accept_after_max must not be below accept_after")


def host_key_file(kind=None):
    algorithm, name = HOST_KEYS[kind or cfg["host_key_type"]]
    path = DATA / name
    if not path.exists():
        asyncssh.generate_private_key(algorithm).write_private_key(path)
        path.chmod(0o600)
    return path


async def stop_ssh():
    for server in ssh_servers:
        server.close()
    ssh_servers.clear()
    await asyncio.sleep(0)


async def start_ssh():
    """Listen on every configured port; if any fails, none are left open."""
    await stop_ssh()
    options = {k: cfg[k] for k in ("kex_algs", "encryption_algs", "mac_algs") if cfg[k]}
    try:
        for port in SSH_PORTS:
            ssh_servers.append(await asyncssh.create_server(
                SSH, SSH_HOST, port, server_host_keys=[str(host_key_file())],
                server_version=cfg["banner"], login_timeout=cfg["login_timeout"], **options))
    except OSError as exc:
        await stop_ssh()
        raise OSError(exc.errno, f"port {port}: {exc.strerror or exc}") from exc
    except Exception:
        await stop_ssh()
        raise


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
        "listening": bool(ssh_servers), "ports": list(SSH_PORTS), "host": SSH_HOST,
        "host_key": {"type": cfg["host_key_type"], "algorithm": key.algorithm.decode(),
                     "fingerprint": key.get_fingerprint()},
        "supported": supported_algs(), "geo": geo.status(),
        "active": {"sessions": len(active), "ips": len(active_by_ip)}})


async def builtin_commands(request):
    user = request.query.get("user", "root")[:64] or "root"
    rows = [{"command": c, "output": o} for c, o in builtins(user).items()]
    rows += [{"command": "echo TEXT",
              "output": "TEXT, with $USER, $HOME, $HOSTNAME, $PWD, $LOGNAME, $SHELL and $UID expanded"},
             {"command": "cd [DIR]", "output": "(no output; changes the directory shown by pwd and the prompt)"}]
    return web.json_response({"user": user, "commands": rows})


async def regenerate_key(request):
    require_json(request)
    path = host_key_file()
    path.unlink()
    previous = dict(cfg)
    await restart_ssh(previous)
    return await server_info(request)


def token_list():
    return query("SELECT id, name, created, last_used FROM api_tokens ORDER BY created DESC")


async def list_tokens(request):
    require_session(request)
    return web.json_response(token_list())


async def create_token(request):
    require_session(request)
    require_json(request)
    body = await request.json()
    name = body.get("name") if isinstance(body, dict) else None
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 64:
        raise web.HTTPBadRequest(text="name must be 1 to 64 characters")
    if len(token_list()) >= 50:
        raise web.HTTPBadRequest(text="Too many tokens; revoke one first")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    with db:
        row = db.execute("INSERT INTO api_tokens(name,hash,created) VALUES(?,?,?)",
                         (name.strip(), token_hash(token), time.time())).lastrowid
    return web.json_response({"id": row, "name": name.strip(), "token": token}, status=201)


async def delete_token(request):
    require_session(request)
    with db:
        deleted = db.execute("DELETE FROM api_tokens WHERE id=?", (int(request.match_info["id"]),)).rowcount
    if not deleted:
        raise web.HTTPNotFound(text="Token not found")
    return web.json_response(token_list())


async def live(request):
    origin = request.headers.get("Origin")
    # browsers always send Origin; scripts using a token may omit it
    if origin is None and request.get("auth") != "token" or origin is not None and origin.split("//")[
        -1] != request.host:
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


def make_app():
    app = web.Application(middlewares=[auth])
    app.add_routes([web.get("/palette.css", palette), web.get("/world.json", world),
                    web.get("/login", login_form), web.post("/login", login), web.post("/logout", logout),
                    web.get("/api/stats", stats), web.get("/api/stats/detail", stats_detail),
                    web.get("/api/credentials", credentials), web.get("/api/commands", commands),
                    web.get("/api/live", live),
                    web.get("/api/sessions", sessions), web.get(r"/api/sessions/{id:\d+}", session),
                    web.get("/api/settings", get_settings), web.post("/api/settings", save_settings),
                    web.get("/api/server", server_info), web.get("/api/builtins", builtin_commands),
                    web.post("/api/server/regenerate-key", regenerate_key),
                    web.get("/api/tokens", list_tokens), web.post("/api/tokens", create_token),
                    web.delete(r"/api/tokens/{id:\d+}", delete_token),
                    web.get("/{tail:.*}", index)])  # last: everything else is the dashboard
    return app


async def main():
    load_sessions()
    await start_ssh()
    runner = web.AppRunner(make_app())
    await runner.setup()
    await web.TCPSite(runner, DASHBOARD_HOST, DASHBOARD_PORT).start()
    ports = ", ".join(f":{p}" for p in SSH_PORTS)
    print(f"SSH on {ports}, dashboard on http://{DASHBOARD_HOST}:{DASHBOARD_PORT}", flush=True)
    await prune()


def cli(
        port: Annotated[list[int], typer.Option("--port", "-p", min=1, max=65535, show_default="2222",
                                                help="SSH port to listen on. Repeat for several ports, e.g. -p 22 -p 2222.")] = None,
        host: Annotated[str, typer.Option(help="Address the SSH ports bind to.")] = "0.0.0.0",
        dashboard_host: Annotated[str, typer.Option(
            help="Address the dashboard binds to. Keep it private or put it behind TLS.")] = "0.0.0.0",
        dashboard_port: Annotated[int, typer.Option(min=1, max=65535, help="Dashboard port.")] = 8080,
        admin_password: Annotated[
            str, typer.Option(envvar="ADMIN_PASSWORD", show_envvar=True, prompt=True, hide_input=True,
                              help="Dashboard password for user 'admin'. Prefer the environment variable.")] = "",
):
    """Run the SSH honeypot and its dashboard."""
    global PASSWORD, SSH_HOST, SSH_PORTS, DASHBOARD_HOST, DASHBOARD_PORT
    ports = sorted(set(port or [2222]))
    if len(admin_password) < 8:
        raise typer.BadParameter("must be at least 8 characters", param_hint="--admin-password / ADMIN_PASSWORD")
    if dashboard_port in ports:
        raise typer.BadParameter(f"port {dashboard_port} is also an SSH port", param_hint="--dashboard-port")
    PASSWORD, SSH_HOST, SSH_PORTS, DASHBOARD_HOST, DASHBOARD_PORT = admin_password, host, ports, dashboard_host, dashboard_port
    try:
        asyncio.run(main())
    except OSError as exc:
        typer.echo(f"Could not listen: {exc}", err=True)
        raise typer.Exit(code=1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    typer.run(cli)
