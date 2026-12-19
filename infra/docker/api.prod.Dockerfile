# syntax=docker/dockerfile:1
# Production image for the WorldNexus backend (apps/api): the API, the Celery
# workers, beat and the migration job all run this image (ADR-0037).
# Build context: apps/api. Multi-arch base (arm64 and x86_64).

# --- build: resolve the locked dependencies and install the project ----------
FROM python:3.13-slim-trixie AS build

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
# Runtime dependencies only (no dev group), exactly as locked.
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
# Installed as a regular package, so entry points (providers) are registered
# and the source tree is not needed at runtime.
RUN uv sync --frozen --no-dev --no-editable

# --- runtime ------------------------------------------------------------------
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    ENVIRONMENT=production \
    # uvicorn reads these; trust X-Forwarded-* only from the reverse proxy's
    # network (set FORWARDED_ALLOW_IPS to its address or subnet), WN-SEC-09.
    FORWARDED_ALLOW_IPS=127.0.0.1 \
    # One process per container: metrics are per process (docs/deployment/observability.md).
    # Scale with more containers rather than more processes.
    WEB_CONCURRENCY=1

# A fixed, unprivileged user (WN-SEC-07). Nothing in the image is writable by it.
RUN groupadd --system --gid 10001 worldnexus \
    && useradd --system --uid 10001 --gid worldnexus --no-create-home --shell /usr/sbin/nologin worldnexus

COPY --from=build /opt/venv /opt/venv
WORKDIR /app
# Migrations run from this image (the one-shot "migrate" service).
COPY alembic.ini ./
COPY alembic ./alembic

USER worldnexus:worldnexus
EXPOSE 8000

# Liveness only: readiness (database, Redis) is /api/v1/health/ready.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"]

# --proxy-headers: client IP and scheme come from the proxy (FORWARDED_ALLOW_IPS).
# Workers, beat and migrate override the command and the healthcheck.
CMD ["uvicorn", "worldnexus.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header", "--timeout-graceful-shutdown", "20"]
