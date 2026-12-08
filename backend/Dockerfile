# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------------------
# docflow backend - multi-stage build following the official uv Docker patterns
# ---------------------------------------------------------------------------
ARG PYTHON_VERSION=3.12

# ---- builder: resolve & install locked deps into /opt/venv -----------------
# (venv lives outside /app so a dev bind-mount of the sources cannot shadow it)
FROM python:${PYTHON_VERSION}-slim-bookworm AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app

# 1) dependencies only (cached layer, invalidated only by pyproject/uv.lock changes)
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

# 2) the project itself
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# ---- dev: adds test/lint tooling, used by docker-compose.dev.yml ------------
FROM builder AS dev
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "docflow.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "/app/docflow", "--reload-dir", "/app/plugins"]

# ---- runtime: slim image, non-root, only the venv + sources -----------------
FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime

RUN groupadd --system --gid 1000 docflow \
 && useradd --system --uid 1000 --gid docflow --home-dir /app docflow \
 && mkdir -p /data && chown docflow:docflow /data

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=docflow:docflow plugins /app/plugins

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DOCFLOW_STORAGE_DIR=/data \
    DOCFLOW_PLUGIN_DIRS=/app/plugins \
    DOCFLOW_ENVIRONMENT=production

USER docflow
EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/api/health').status != 200)"

CMD ["uvicorn", "docflow.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
