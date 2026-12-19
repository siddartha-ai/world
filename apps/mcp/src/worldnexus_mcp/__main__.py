"""Run the WorldNexus MCP server over stdio: ``worldnexus-mcp`` or
``python -m worldnexus_mcp``.

Configuration (environment): WORLDNEXUS_API_URL (default http://localhost:8000),
WORLDNEXUS_API_KEY (optional), WORLDNEXUS_TIMEOUT_SECONDS (15),
WORLDNEXUS_MAX_RESPONSE_BYTES (5 MiB). Logs go to stderr; stdout carries the
protocol.
"""

import asyncio
import logging
import sys

from pydantic import ValidationError

from worldnexus_mcp.config import McpConfig
from worldnexus_mcp.server import open_server


async def _serve(config: McpConfig) -> None:
    async with open_server(config) as server:
        await server.run_stdio_async()


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    try:
        config = McpConfig.from_env()
    except ValidationError as exc:
        print(f"worldnexus-mcp: invalid configuration: {exc}", file=sys.stderr)
        return 2
    asyncio.run(_serve(config))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
