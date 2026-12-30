# SSH honeypot

## Running

```sh
cd web && bun install && bun run build && cd ../backend
uv sync
ADMIN_PASSWORD='a long passphrase' uv run python main.py --port 22 --port 2222
```

The Python server lives in `backend/` and the dashboard (React) in `web/`. The server
serves `web/dist`; set `WEB_DIR` to use another build. For frontend work, run
`bun run dev` in `web/` (port 3000, proxies to the server on 8080). The Docker image
builds the dashboard in its own bun stage.

Repeat `--port`/`-p` for every SSH port to listen on (default: 2222). If any
port cannot be bound, nothing is started. The dashboard is at
http://127.0.0.1:8080 by default. Run `python main.py --help` for `--host`,
`--dashboard-host` and `--dashboard-port`. Set `DATA_DIR` to keep the database
and host keys somewhere other than next to `main.py`.

### Ports below 1024

Linux only lets root bind ports below 1024, so `--port 22` fails with
"permission denied" for a normal user. Pick one:

- **Docker Compose (recommended)**: Docker binds the host ports and forwards
  them to an unprivileged container. See below.
- **Capability**: `sudo setcap cap_net_bind_service=+ep "$(readlink -f .venv/bin/python)"`.
  Applies to that whole interpreter and must be redone when uv replaces it.
- **systemd**: add `AmbientCapabilities=CAP_NET_BIND_SERVICE` to the unit.
- **Redirect**: keep 2222 and add
  `iptables -t nat -A PREROUTING -p tcp --dport 22 -j REDIRECT --to-port 2222`.

### Docker

```sh
cp .env.example .env   # set ADMIN_PASSWORD
docker compose up -d --build
```

The container runs as a non-root user with all capabilities dropped and a
read-only filesystem; it listens on 22 and 2222 inside, and `docker-compose.yml` maps
host ports 22 and 2222 to the same container ports so the dashboard shows the port that was hit (add a
matching `--port` in the Dockerfile `CMD` and a compose line for more ports). Move the host's
real sshd off port 22 first. The dashboard is published on 127.0.0.1:8080 only.
Database, host keys and the GeoIP file are stored on the host in `./backend/data`
(change it with `DATA_DIR` in `.env`). The container runs as uid/gid
1000:1000 so it can write to that directory; if `id -u` and `id -g` print
something else, set `PUID` and `PGID` in `.env`, or `chown` the directory to
match. If you run Compose as root (a fresh VPS, say), Docker creates `./backend/data`
owned by root: either `chown 1000:1000 backend/data` before starting, or set
`PUID=0`/`PGID=0` to run as root inside the container (capabilities are
dropped and the filesystem is read-only either way). Because `./backend/data` is also where
`download_dbs.py` writes by default, running it on the host is enough for the
container to pick up the IP data files. Seed demo data with
`docker compose run --rm --entrypoint python honeypot seed_data.py --database /data/honeypot.db`
or run `python seed_data.py --database data/honeypot.db` on the host.
Attacker IPs are preserved on Linux (iptables DNAT); Docker Desktop on macOS
and Windows shows the gateway address instead.

## Dashboard access

Log in as `admin` with `ADMIN_PASSWORD` (at least 8 characters; the server
refuses to start without it). Logins use an `HttpOnly`, `SameSite=Strict`
cookie that lasts 12 hours of inactivity and is forgotten on restart. An IP is
locked out for 15 minutes after 5 failed logins or token checks, so behind a
reverse proxy make sure the proxy passes the real client address or every
visitor shares the same counter. The dashboard binds to localhost; expose it
only through TLS (set `X-Forwarded-Proto: https` so the cookie is marked
`Secure`).

### API tokens

Scripts can use the same endpoints (`/api/stats`, `/api/sessions`, `/api/settings`,
`/api/server`, …) with a token instead of a cookie:

```sh
curl -H "Authorization: Bearer shk_..." http://127.0.0.1:8080/api/sessions?limit=10
```

Create and revoke tokens under Settings → API tokens. Only a hash is stored,
so each token is shown once. Tokens can do everything the dashboard can,
except manage tokens; that always needs a browser login.

## Dashboard

- **Overview**: headline numbers compared with the previous period, a connection chart, live activity, a map preview and the latest sessions.
- **Map**: zoomable world map (scroll or pinch to zoom, drag to pan, arrow keys and +/- when focused). Select a country, by clicking it or from the list, to see its most recent requests and a link to all its sessions. Deep links look like `#/map/DE`.
- **Statistics**: connections over time, how far attackers get, session length, time of day, day of week and rankings for countries, IPs, usernames, passwords, credential pairs, commands, SSH clients, public keys, client fingerprints and ports hit.
- **Sessions**: filter by IP, country, time range, duration, activity (connection only, logins, commands), still connected, and text found in usernames, passwords or commands; sort by newest, longest or most commands. A session's page shows everything the client handed over: a "Traits" panel (auth methods, timing between attempts, PTY and environment, exec vs shell, subsystems, forwarding, protocol features such as strict KEX or ext-info, negotiated algorithms) with every public key offered and how many sessions and IPs have used the same key, plus a "Seen before?" panel linking other sessions from the same IP, the same client fingerprint and the same client string.

## What is recorded per session

Besides credentials and commands: the honeypot port that was hit, the client
version string, the user it logged in as and how (password or public key), the
terminal type and size, environment variables, subsystem requests such as
`sftp`, local and remote port-forward requests, and debug messages.

Each connection also gets a [HASSH](https://github.com/salesforce/hassh)
fingerprint: an MD5 of the key-exchange, cipher, MAC and compression lists the
client offers. Those lists come from the SSH library the bot was built with,
so they stay the same when it changes IP or fakes its version banner. The
Sessions list and the API accept `hassh=`, `client=` and `pubkey=` filters, and the
fingerprint's algorithm lists are kept in the `fingerprints` table.
- **Commands**: every distinct command visitors tried to run, with attempts, source IPs and first and last seen; search, filter by time range and sort.
- **Settings**.

Python commands in this README run from `backend/`; tests: `uv run python -m unittest discover -s tests`.

## Generate sample data

Start the application once to create `honeypot.db`, then run:

```sh
python seed_data.py
```

This appends 500 synthetic sessions and their events over the last seven days.
The generated IP addresses are reserved for documentation. Existing records and
settings are not changed, but sample data is not distinguished from real
traffic in the dashboard. Use a separate database if that matters.

Add `--geo` to use random real public IPs from around the world (picked from
the GeoIP database, see below) so the map has data. The addresses are real, so
only use it for local demos.

Use `--count 1000`, `--days 30`, `--seed 42`, or `--database /path/to/honeypot.db`
to customize generation. The database must already exist and have the
application's schema. Running the script again appends more data. Data older
than the configured retention period will be removed by the application.
Run `python seed_data.py --help` for all options.

## Export credentials

`python export_credentials.py -o credentials.csv` writes every captured login
attempt (time, IP, username, password, session). Add `--unique` for one row per
username/password pair with a count and first/last seen. Without `-o` it prints
to stdout; `--database` overrides the database path. It opens the database
read-only, so it is safe to run while the honeypot is running.

## IP enrichment (location, network owner, Tor, cloud)

The dashboard shows a map, per-country stats, the network (ASN and operator)
behind each IP, and tags for Tor exit nodes and cloud providers. All of it uses
offline files, so no IP address is ever sent to a third party. Fetch them once,
and again monthly to refresh:

```
python download_dbs.py            # everything
python download_dbs.py tor cloud  # or only some: city, asn, tor, cloud
```

This downloads, into `data/`:

- `dbip-city-lite.mmdb`: [DB-IP City Lite](https://db-ip.com/db/download/ip-to-city-lite) for locations
- `dbip-asn-lite.mmdb`: [DB-IP ASN Lite](https://db-ip.com/db/download/ip-to-asn-lite) for network owners
  (both CC BY 4.0, attribution shown in the dashboard)
- `tor-exits.txt`: the Tor Project's exit node list
- `cloud-ranges.json`: published address ranges of AWS, Google Cloud, Oracle Cloud and Cloudflare. Other
  hosting providers (DigitalOcean, Hetzner, OVH, Azure and more) are recognised by AS number.

Set `GEOIP_DB` to use another MaxMind-format city file and `GEOIP_ASN_DB` for the ASN file; the Tor and
cloud files are read from the same directory as the city file. Updates are picked up
without a restart, and any file may be missing: that feature then shows a hint or is skipped.
Lookups happen at view time, so old sessions gain the data too. The Tor list and cloud ranges change
often, so refresh them more frequently (for example daily from cron) if you rely on the tags.

Accuracy is city-level at best. Private and documentation IPs (including
those from `seed_data.py` unless run with `--geo`) show as "Unknown". The map outline comes from
Natural Earth via `build_world_map.py countries-110m.json world-countries.json` (writes `world.json`; sources are the `world-atlas` and `world-countries` npm packages).
