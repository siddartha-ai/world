"""Search a WorldNexus instance for recent events and print them with credits.

WORLDNEXUS_API_URL=http://localhost:8000 python examples/search_events.py flood IN
"""

import sys
from datetime import UTC, datetime, timedelta

from worldnexus_sdk import WorldNexus, WorldNexusError


def main(query: str, country: str | None) -> int:
    since = datetime.now(UTC) - timedelta(days=7)
    try:
        with WorldNexus() as client:
            page = client.events.search(
                query, countries=[country] if country else None, since=since, limit=20
            )
    except WorldNexusError as error:
        print(f"WorldNexus: {error}", file=sys.stderr)
        return 1
    if not page.items:
        print("Nothing stored matches (that does not mean nothing happened).")
    for event in page.items:
        place = event.country.code if event.country else "--"
        print(f"{event.occurred_at:%Y-%m-%d %H:%M} {event.severity.level:<8} {place} {event.title}")
    for source in page.sources:
        print(f"Source: {source.attribution} ({source.license})")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    raise SystemExit(main(args[0] if args else "earthquake", args[1] if len(args) > 1 else None))
