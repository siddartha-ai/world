# syntax=docker/dockerfile:1
# Image for the WorldNexus MCP server (apps/mcp, ADR-0035). Build context: apps/mcp.
# Multi-arch base: runs natively on Apple Silicon (arm64) and x86_64.
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH \
    RUFF_CACHE_DIR=/tmp/.ruff_cache \
    MYPY_CACHE_DIR=/tmp/.mypy_cache \
    PYTEST_ADDOPTS="-p no:cacheprovider"

RUN pip install --no-cache-dir uv==0.11.32

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen

# Speaks MCP over stdin/stdout: run with `docker compose run --rm -i mcp`.
# Reads only; runs as an unprivileged user.
USER nobody
CMD ["worldnexus-mcp"]
