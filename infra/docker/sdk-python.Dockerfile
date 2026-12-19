# syntax=docker/dockerfile:1
# Image for checking the Python SDK and CLI (sdks/python, ADR-0036). Build context: sdks/python.
# Multi-arch base: runs natively on Apple Silicon (arm64) and x86_64.
FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    RUFF_CACHE_DIR=/tmp/.ruff_cache \
    MYPY_CACHE_DIR=/tmp/.mypy_cache \
    PYTEST_ADDOPTS="-p no:cacheprovider"

RUN pip install --no-cache-dir uv==0.11.32

# The compose service mounts ./sdks at /sdks (the tests read sdks/openapi.json).
WORKDIR /sdks/python

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

COPY . .
RUN uv sync --frozen

CMD ["worldnexus", "--help"]
