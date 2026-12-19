"""Manage public API keys (ADR-0034): ``python -m worldnexus.apikeys`` (``make apikey``).

    python -m worldnexus.apikeys create NAME [--rate-limit N]  # prints the key once
    python -m worldnexus.apikeys list                          # never shows keys
    python -m worldnexus.apikeys revoke PREFIX

Clients send the key in the ``X-API-Key`` header. Only its SHA-256 hash is stored,
so a lost key cannot be recovered: revoke it and create another.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence

from worldnexus.core.settings import Settings, get_settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.identity import (
    ApiKeyInfo,
    ApiKeyNotFoundError,
    create_api_key,
    list_api_keys,
    revoke_api_key,
)


def _as_dict(info: ApiKeyInfo) -> dict[str, object]:
    return {
        "name": info.name,
        "prefix": info.prefix,
        "rate_limit_per_minute": info.rate_limit_per_minute,
        "created_at": info.created_at.isoformat(),
        "revoked_at": info.revoked_at.isoformat() if info.revoked_at else None,
    }


async def _run(settings: Settings, args: argparse.Namespace) -> int:
    engine = create_async_db_engine(settings)
    sessions = create_async_session_factory(engine)
    try:
        async with sessions() as session:
            if args.command == "create":
                info, key = await create_api_key(
                    session, args.name, rate_limit_per_minute=args.rate_limit
                )
                await session.commit()
                print(json.dumps({**_as_dict(info), "key": key}, indent=2))
                print("Store the key now: it is not shown again.", file=sys.stderr)
            elif args.command == "list":
                print(json.dumps([_as_dict(i) for i in await list_api_keys(session)], indent=2))
            else:
                try:
                    info = await revoke_api_key(session, args.prefix)
                except ApiKeyNotFoundError as exc:
                    print(exc.detail, file=sys.stderr)
                    return 1
                await session.commit()
                print(json.dumps(_as_dict(info), indent=2))
    finally:
        await engine.dispose()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldnexus.apikeys", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a key and print it once")
    create.add_argument("name", help="what the key is for (no personal data needed)")
    create.add_argument("--rate-limit", type=int, default=None, help="requests per minute")
    commands.add_parser("list", help="list keys (never the keys themselves)")
    revoke = commands.add_parser("revoke", help="revoke a key by its prefix")
    revoke.add_argument("prefix")
    args = parser.parse_args(argv)
    try:
        return asyncio.run(_run(get_settings(), args))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
