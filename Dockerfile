FROM oven/bun:1 AS web
WORKDIR /web
COPY web/package.json web/bun.lock ./
RUN bun install --frozen-lockfile
COPY web/ ./
RUN bun run build

FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PYTHONUNBUFFERED=1
WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/main.py backend/geo.py backend/download_dbs.py backend/seed_data.py backend/index.html backend/palette.css backend/world.json ./
COPY --from=web /web/dist ./web

# The container never needs root: Docker binds the privileged host ports and forwards them.
RUN useradd --system --uid 10001 --create-home honey && mkdir -p /data && chown honey:honey /data
USER honey
ENV PATH="/opt/venv/bin:$PATH" DATA_DIR=/data WEB_DIR=/app/web GEOIP_DB=/data/dbip-city-lite.mmdb
VOLUME /data
EXPOSE 2222 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/login', timeout=4)" || exit 1

ENTRYPOINT ["python", "main.py", "--dashboard-host", "0.0.0.0"]
CMD ["--port", "22","--port", "2222"]
