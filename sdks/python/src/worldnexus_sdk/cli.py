"""``worldnexus``: a command-line tool for the WorldNexus public API.

Text from the API comes from external feeds, so everything printed as a table
is stripped of control and bidirectional characters (no terminal escape
injection). ``--json`` prints the API's data as JSON for scripts.

Exit codes: 0 success, 1 the API answered with an error, 2 bad usage or
configuration, 3 the API could not be reached.
"""

import argparse
import getpass
import json
import re
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Final, TextIO

from pydantic import BaseModel

from worldnexus_sdk import __version__, config
from worldnexus_sdk.client import WorldNexus
from worldnexus_sdk.errors import ApiConnectionError, ApiError, ConfigurationError
from worldnexus_sdk.models import Event, EventDetail, Page

EXIT_API_ERROR: Final = 1
EXIT_USAGE: Final = 2
EXIT_CONNECTION: Final = 3
_UNSAFE: Final = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_RELATIVE: Final = re.compile(r"^(\d{1,4})([mhdw])$")
_UNITS: Final = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
SEVERITIES: Final = ("unknown", "minor", "moderate", "severe", "extreme")


def clean(value: object, width: int | None = None) -> str:
    """Printable text: control/bidi characters become spaces, then truncate."""
    text = "" if value is None else _UNSAFE.sub(" ", str(value))
    if width is not None and len(text) > width:
        text = text[: max(width - 1, 0)] + "…"
    return text


def parse_time(value: str) -> datetime:
    """ISO 8601 with an offset, or a duration before now: 30m, 24h, 7d, 2w."""
    if match := _RELATIVE.fullmatch(value.strip()):
        amount, unit = match.groups()
        return datetime.now(UTC) - timedelta(**{_UNITS[unit]: int(amount)})
    try:
        moment = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        msg = f"{value!r} is not ISO 8601 or a duration like 24h"
        raise argparse.ArgumentTypeError(msg) from exc
    if moment.tzinfo is None:
        msg = f"{value!r} has no UTC offset (add Z or +00:00)"
        raise argparse.ArgumentTypeError(msg)
    return moment


def _country(value: str) -> str:
    if len(value) != 2 or not value.isascii() or not value.isalpha():
        msg = f"{value!r} is not an ISO 3166-1 alpha-2 code"
        raise argparse.ArgumentTypeError(msg)
    return value.upper()


def _limit(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 200:
        raise argparse.ArgumentTypeError("limit must be between 1 and 200")
    return number


def table(rows: Sequence[Sequence[object]], headers: Sequence[str], out: TextIO) -> None:
    cells = [[clean(h) for h in headers], *[[clean(c, 60) for c in row] for row in rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    for index, row in enumerate(cells):
        out.write("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() + "\n")
        if index == 0:
            out.write("  ".join("-" * w for w in widths) + "\n")


def _time(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC") if value else ""


def _dump(value: BaseModel | Sequence[BaseModel], out: TextIO) -> None:
    # Any: JSON-ready data from the models.
    data: Any = (
        value.model_dump(mode="json")
        if isinstance(value, BaseModel)
        else [v.model_dump(mode="json") for v in value]
    )
    json.dump(data, out, indent=2, ensure_ascii=False)
    out.write("\n")


def _credit(page: Page[Any], out: TextIO, err: TextIO) -> None:
    sources = page.sources or [item.source for item in page.items if item.source is not None]
    names = list(dict.fromkeys(clean(s.attribution, 120) for s in sources))
    if names:
        out.write(f"\nSources: {'; '.join(names)}\n")
    if page.next_cursor:
        err.write(f"More results: add --cursor {clean(page.next_cursor)}\n")


def _event_rows(items: Sequence[Event]) -> list[list[object]]:
    return [
        [
            _time(e.occurred_at),
            e.severity.level,
            e.category.slug,
            e.country.code if e.country else "",
            e.title,
            e.id,
        ]
        for e in items
    ]


# --- commands ---------------------------------------------------------------------------

Handler = Callable[[argparse.Namespace, WorldNexus, TextIO, TextIO], None]


def cmd_status(args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO) -> None:
    status = client.status()
    if args.json:
        return _dump(status, out)
    out.write(f"API:         {clean(status.api_url)}\n")
    out.write(f"Version:     {clean(status.liveness.version)}\n")
    out.write(f"Environment: {clean(status.liveness.environment)}\n")
    out.write(f"Ready:       {clean(status.readiness.status)}\n")
    for name, check in sorted(status.readiness.checks.items()):
        state = check.get("status") if isinstance(check, dict) else check
        out.write(f"  {clean(name)}: {clean(state)}\n")
    out.write(f"Key:         {'yes' if client.has_api_key else 'no (anonymous limit)'}\n\n")
    rows = [
        [p.slug, "yes" if p.enabled else "no", p.health.status, _time(p.health.last_success_at)]
        for p in status.providers
    ]
    table(rows, ["SOURCE", "ENABLED", "HEALTH", "LAST SUCCESS"], out)


def cmd_events_search(
    args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO
) -> None:
    page = client.events.search(
        " ".join(args.query) if args.query else None,
        categories=args.category,
        countries=args.country,
        severities=args.severity,
        sources=args.source,
        since=args.since,
        until=args.until,
        sort=args.sort,
        limit=args.limit,
        cursor=args.cursor,
    )
    if args.json:
        return _dump(page, out)
    if not page.items:
        out.write("No stored events match.\n")
        return None
    table(_event_rows(page.items), ["OCCURRED", "SEVERITY", "CATEGORY", "CC", "TITLE", "ID"], out)
    _credit(page, out, err)
    return None


def cmd_events_get(args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO) -> None:
    event: EventDetail = client.events.get(args.event_id)
    if args.json:
        return _dump(event, out)
    category = event.category.slug
    if event.subcategory:
        category += f" / {event.subcategory.slug}"
    severity: str = event.severity.level
    if event.severity.native:
        severity += f" ({event.severity.native} {event.severity.unit or ''}".rstrip() + ")"
    country = f"{event.country.code} {event.country.name or ''}" if event.country else ""
    location = ""
    if event.location:
        point = event.location
        location = f"{point.lat}, {point.lon} {point.place_name or ''}"
    lines = [
        ("Title", event.title),
        ("ID", event.id),
        ("Category", category),
        ("Status", event.status),
        ("Severity", severity),
        ("Occurred", _time(event.occurred_at)),
        ("Country", country),
        ("Location", location),
        ("Link", event.source_url or ""),
    ]
    for label, value in lines:
        out.write(f"{label + ':':<10}{clean(value)}\n")
    if event.description:
        out.write(f"\n{clean(event.description, 2000)}\n")
    out.write(f"\nSource records: {len(event.source_records)}, evidence: {len(event.evidence)}\n")
    if event.source:
        out.write(f"Source: {clean(event.source.attribution)} ({clean(event.source.license)})\n")
    return None


def cmd_countries(args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO) -> None:
    countries = client.countries.list()
    if args.json:
        return _dump(countries, out)
    table([[c.code, c.alpha3, c.name] for c in countries], ["CODE", "ALPHA3", "NAME"], out)
    return None


def cmd_earthquakes(args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO) -> None:
    page = client.earthquakes.list(
        min_magnitude=args.min_magnitude,
        countries=args.country,
        since=args.since,
        until=args.until,
        limit=args.limit,
        cursor=args.cursor,
    )
    if args.json:
        return _dump(page, out)
    if not page.items:
        out.write("No stored earthquakes match.\n")
        return None
    rows = [
        [
            _time(q.occurred_at),
            "" if q.earthquake.magnitude is None else f"{q.earthquake.magnitude:g}",
            "" if q.earthquake.depth_km is None else f"{q.earthquake.depth_km:g}",
            q.earthquake.review_status or "",
            q.title,
            q.id,
        ]
        for q in page.items
    ]
    table(rows, ["OCCURRED", "MAG", "DEPTH KM", "REVIEW", "TITLE", "ID"], out)
    _credit(page, out, err)
    return None


def cmd_sources(args: argparse.Namespace, client: WorldNexus, out: TextIO, err: TextIO) -> None:
    providers = client.sources.list()
    if args.json:
        return _dump(providers, out)
    rows = [
        [p.slug, "yes" if p.enabled else "no", p.health.status, p.attribution.license, p.name]
        for p in providers
    ]
    table(rows, ["SOURCE", "ENABLED", "HEALTH", "LICENSE", "NAME"], out)
    return None


def cmd_config(args: argparse.Namespace, out: TextIO, err: TextIO) -> None:
    path = config.config_path()
    if args.config_command == "path":
        out.write(f"{path}\n")
    elif args.config_command == "show":
        resolved = config.resolve({"api-url": args.api_url, "timeout": args.timeout})
        for key, setting in resolved.items():
            value = config.mask(setting.value) if key == "api-key" else setting.value
            out.write(f"{key:<8} {clean(value)}  ({setting.origin})\n")
        out.write(f"file     {path}\n")
    elif args.config_command == "set":
        value = args.value
        if value is None or value == "-":
            if args.key != "api-key":
                raise ConfigurationError(f"give a value for {args.key}")
            value = sys.stdin.readline() if value == "-" else getpass.getpass("API key: ")
        stored = config.read_file(path)
        stored[args.key] = config.validate(args.key, value)
        config.write_file(path, stored)
        out.write(f"Saved {args.key} to {path}\n")
    elif args.config_command == "unset":
        stored = config.read_file(path)
        if stored.pop(args.key, None) is not None:
            config.write_file(path, stored)
        out.write(f"Removed {args.key} from {path}\n")


# --- parser -----------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="worldnexus",
        description="Query a WorldNexus instance's public API.",
        epilog="The API key comes from WORLDNEXUS_API_KEY or `worldnexus config set api-key`.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--api-url", help="WorldNexus base URL (default http://localhost:8000)")
    parser.add_argument("--timeout", help="Seconds to wait for each request (default 15)")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of tables")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    commands.add_parser("status", help="API health, readiness and data sources")

    events = commands.add_parser("events", help="Search events or show one")
    event_commands = events.add_subparsers(dest="events_command", required=True, metavar="ACTION")
    search = event_commands.add_parser("search", help="Search stored events, newest first")
    search.add_argument("query", nargs="*", help="Words in the title or description")
    search.add_argument("--category", action="append", help="Category slug (repeatable)")
    search.add_argument(
        "--country", action="append", type=_country, help="ISO alpha-2 (repeatable)"
    )
    search.add_argument("--severity", action="append", choices=SEVERITIES, help="(repeatable)")
    search.add_argument("--source", action="append", help="Source slug (repeatable)")
    _time_window(search)
    search.add_argument("--sort", choices=("newest", "oldest"), default="newest")
    _paging(search)
    get = event_commands.add_parser("get", help="One event with its sources")
    get.add_argument("event_id", help="Event ID (UUID)")

    countries = commands.add_parser("countries", help="Countries")
    country_commands = countries.add_subparsers(
        dest="countries_command", required=True, metavar="ACTION"
    )
    country_commands.add_parser("list", help="Every ISO 3166-1 country")

    quakes = commands.add_parser("earthquakes", help="Recent earthquakes")
    quakes.add_argument("--min-magnitude", type=float, help="Lowest magnitude")
    quakes.add_argument(
        "--country", action="append", type=_country, help="ISO alpha-2 (repeatable)"
    )
    _time_window(quakes)
    _paging(quakes)

    commands.add_parser("sources", help="Data sources with license and health")

    settings = commands.add_parser("config", help="Show or change saved settings")
    config_commands = settings.add_subparsers(
        dest="config_command", required=True, metavar="ACTION"
    )
    config_commands.add_parser("show", help="Effective settings and where each comes from")
    config_commands.add_parser("path", help="Print the config file path")
    set_ = config_commands.add_parser("set", help="Save a setting (api-url, api-key, timeout)")
    set_.add_argument("key", choices=config.KEYS)
    set_.add_argument(
        "value", nargs="?", help="Value; for api-key leave it out to be prompted, or - for stdin"
    )
    unset = config_commands.add_parser("unset", help="Remove a saved setting")
    unset.add_argument("key", choices=config.KEYS)
    return parser


def _time_window(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--since", type=parse_time, help="ISO 8601 time or duration, e.g. 24h")
    parser.add_argument("--until", type=parse_time, help="ISO 8601 time or duration")


def _paging(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--limit", type=_limit, default=20, help="Items per page (1-200)")
    parser.add_argument("--cursor", help="Cursor printed by the previous page")


def _handler(args: argparse.Namespace) -> Handler:
    if args.command == "events":
        return cmd_events_search if args.events_command == "search" else cmd_events_get
    return {
        "status": cmd_status,
        "countries": cmd_countries,
        "earthquakes": cmd_earthquakes,
        "sources": cmd_sources,
    }[args.command]


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    err: TextIO | None = None,
    client_factory: Callable[..., WorldNexus] = WorldNexus,
) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    try:
        if args.command == "config":
            cmd_config(args, out, err)
            return 0
        settings = config.resolve({"api-url": args.api_url, "timeout": args.timeout})
        timeout = float(config.validate("timeout", settings["timeout"].value or ""))
        with client_factory(
            settings["api-url"].value, settings["api-key"].value or "", timeout=timeout
        ) as client:
            _handler(args)(args, client, out, err)
    except ConfigurationError as exc:
        err.write(f"worldnexus: {clean(exc)}\n")
        return EXIT_USAGE
    except ValueError as exc:
        err.write(f"worldnexus: {clean(exc)}\n")
        return EXIT_USAGE
    except ApiConnectionError as exc:
        err.write(f"worldnexus: {clean(exc)}\n")
        return EXIT_CONNECTION
    except ApiError as exc:
        err.write(f"worldnexus: {clean(exc)}\n")
        for entry in exc.errors[:10]:
            location = ".".join(str(part) for part in entry.get("location", []))
            err.write(f"  {clean(location)}: {clean(entry.get('message'))}\n")
        return EXIT_API_ERROR
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
