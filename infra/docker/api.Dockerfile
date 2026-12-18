# syntax=docker/dockerfile:1
# Development image for the WorldNexus API (apps/api). Build context: apps/api.
# Multi-arch base: runs natively on Apple Silicon (arm64) and x86_64.
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    # Precompile dependencies to bytecode at build time: faster container start.
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH \
    # Keep tool caches out of the bind-mounted source tree.
    RUFF_CACHE_DIR=/tmp/.ruff_cache \
    MYPY_CACHE_DIR=/tmp/.mypy_cache \
    PYTEST_ADDOPTS="-p no:cacheprovider"

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app

# Dependencies first, so editing source code does not invalidate this layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen

EXPOSE 8000

# Dev only: the source is bind-mounted over /app and reloaded on change.
# Runs as root so formatters can write to the bind mount on any host; this
# image is never used in production.
CMD ["uvicorn", "worldnexus.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "src"]
