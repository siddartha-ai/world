"""Check the configuration before a deployment starts anything.

    python -m worldnexus.configcheck            # validate environment variables
    python -m worldnexus.configcheck --connect  # and reach PostgreSQL and Redis

Validation is the same the API and workers run at startup, including the
production rules (ADR-0037). Errors name the variable and the rule, never its
value, so the output is safe to paste into an issue.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from worldnexus.core.settings import Settings


def _describe(error: ValidationError) -> list[str]:
    lines = []
    for item in error.errors(include_input=False, include_url=False, include_context=False):
        location = ".".join(str(part) for part in item["loc"]).upper() or "SETTINGS"
        lines.append(f"  {location}: {item['msg']}")
    return lines


async def _connect(settings: Settings) -> list[str]:
    """Problems reaching the database and Redis; empty when both answer."""
    problems: list[str] = []
    engine = create_async_engine(str(settings.database_url), pool_pre_ping=False)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:  # reported, not handled: any failure is a finding
        problems.append(f"  DATABASE_URL: cannot connect ({type(exc).__name__})")
    finally:
        await engine.dispose()
    redis = Redis.from_url(str(settings.redis_url), socket_connect_timeout=5)
    try:
        await redis.ping()
    except Exception as exc:
        problems.append(f"  REDIS_URL: cannot connect ({type(exc).__name__})")
    finally:
        await redis.aclose()
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldnexus.configcheck")
    parser.add_argument(
        "--connect", action="store_true", help="also connect to PostgreSQL and Redis"
    )
    args = parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as exc:
        print("Configuration is invalid:", file=sys.stderr)
        print("\n".join(_describe(exc)), file=sys.stderr)
        return 1
    if args.connect:
        problems = asyncio.run(_connect(settings))
        if problems:
            print("Configuration is valid, but:", file=sys.stderr)
            print("\n".join(problems), file=sys.stderr)
            return 2
    print(f"Configuration OK (environment: {settings.environment.value}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
