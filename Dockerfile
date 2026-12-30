FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY main.py geo.py download_dbs.py seed_data.py index.html palette.css world.json ./

# The container never needs root: Docker binds the privileged host ports and forwards them.
RUN useradd --system --uid 10001 --create-home honey && mkdir -p /data && chown honey:honey /data
USER honey
ENV PATH="/opt/venv/bin:$PATH" DATA_DIR=/data GEOIP_DB=/data/dbip-city-lite.mmdb
VOLUME /data
EXPOSE 2222 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/login', timeout=4)" || exit 1

ENTRYPOINT ["python", "main.py", "--dashboard-host", "0.0.0.0"]
CMD ["--port", "22","--port", "2222"]
