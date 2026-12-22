"""Risk indicator evaluation: ``python -m worldnexus.risk`` (``make risk``), ADR-0041.

    python -m worldnexus.risk evaluate                      # backtest on the recorded USGS catalog
    python -m worldnexus.risk evaluate --window-days 7      # ...with 7-day windows (7, 30 or 90)
    python -m worldnexus.risk evaluate --catalog FILE.csv   # another FDSN CSV export
    python -m worldnexus.risk evaluate --database --windows 52  # this instance's stored events

Prints JSON: how often real counts fell inside the stated 90% usual range, above
it and below it, for the method as built and for a Poisson-only variant.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db import create_async_db_engine, create_async_session_factory
from worldnexus.modules.risk.evaluation import (
    Backtest,
    Tally,
    backtest,
    evaluate_catalog,
    read_usgs_catalog,
)
from worldnexus.modules.risk.indicators import BASELINE_WINDOWS, METHOD_VERSION, RANGE_LEVEL
from worldnexus.modules.risk.service import database_series

DEFAULT_CATALOG = (
    Path(__file__).resolve().parents[2] / "tests/fixtures/risk_eval/usgs-m5.5-2016-2025.csv.gz"
)
CATALOG_START = datetime(2016, 1, 1, tzinfo=UTC)
CATALOG_END = datetime(2026, 1, 1, tzinfo=UTC)


def _tally(tally: Tally) -> dict[str, object]:
    def share(n: int) -> float | None:
        return round(n / tally.tested, 4) if tally.tested else None

    return {
        "windows_tested": tally.tested,
        "inside_range": share(tally.inside),
        "above_range": share(tally.above),
        "below_range": share(tally.below),
    }


def _report(result: Backtest) -> dict[str, object]:
    return {
        "method_version": METHOD_VERSION,
        "nominal_range": RANGE_LEVEL,
        "baseline_windows": BASELINE_WINDOWS,
        "series_tested": result.series,
        "method": _tally(result.chosen),
        "by_distribution": {k: _tally(v) for k, v in sorted(result.by_distribution.items())},
        "poisson_only": _tally(result.poisson_only),
    }


async def _database(settings: Settings, window_days: int, windows: int) -> dict[str, object]:
    engine = create_async_db_engine(settings)
    try:
        async with create_async_session_factory(engine)() as session:
            series = await database_series(
                session, window_days=window_days, windows=windows, now=datetime.now(UTC)
            )
    finally:
        await engine.dispose()
    report = _report(backtest(series))
    report["data"] = {"source": "database", "window_days": window_days, "windows": windows}
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldnexus.risk", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    evaluate = commands.add_parser("evaluate", help="backtest the activity indicator")
    evaluate.add_argument("--window-days", type=int, choices=(7, 30, 90), default=30)
    evaluate.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    evaluate.add_argument("--database", action="store_true", help="use stored events instead")
    evaluate.add_argument("--windows", type=int, default=52, help="past windows (database)")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.database:
        if args.window_days not in (7, 30):
            parser.error("--database supports --window-days 7 or 30")
        report = asyncio.run(_database(settings, args.window_days, args.windows))
    else:
        events = read_usgs_catalog(args.catalog)
        evaluation = evaluate_catalog(
            events, start=CATALOG_START, end=CATALOG_END, window_days=args.window_days
        )
        report = _report(evaluation.result)
        report["data"] = {
            "source": str(args.catalog.name),
            "events": evaluation.events,
            "regions": evaluation.groups_total,
            "window_days": args.window_days,
            "period": [CATALOG_START.isoformat(), CATALOG_END.isoformat()],
        }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
