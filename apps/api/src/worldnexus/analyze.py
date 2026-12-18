"""Manual control of the intelligence processing pipeline: ``python -m worldnexus.analyze``
(``make analyze``). Runs the same engine as the Celery task, in this process.

    python -m worldnexus.analyze run [--limit N]   # enqueue changed records, process one batch
    python -m worldnexus.analyze run --until-empty # ...and keep going while jobs are due
    python -m worldnexus.analyze backfill          # enqueue every stored record version
    python -m worldnexus.analyze status            # pipeline health as JSON
    python -m worldnexus.analyze retry --dead      # put every dead job back in the queue
    python -m worldnexus.analyze retry JOB_ID ...  # retry specific failed or dead jobs
"""

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.analysis import enqueue_all_records, run_pipeline
from worldnexus.modules.analysis.service import (
    JobNotFoundError,
    JobNotRetryableError,
    pipeline_health,
    retry_dead_jobs,
    retry_job,
)


async def _run(settings: Settings, limit: int | None, until_empty: bool) -> int:
    totals: dict[str, int] = {}
    while True:
        report = await run_pipeline(settings=settings, limit=limit, worker="cli")
        print(json.dumps(report.as_dict(), indent=2))
        for key, value in report.outcomes.items():
            totals[key] = totals.get(key, 0) + value
        if not until_empty or report.claimed == 0:
            break
    return 1 if totals.get("failed", 0) + totals.get("dead", 0) else 0


async def _with_session(settings: Settings, action: str, job_ids: Sequence[str]) -> int:
    engine = create_async_db_engine(settings)
    sessions = create_async_session_factory(engine)
    try:
        async with sessions() as session:
            now = datetime.now(UTC)
            if action == "status":
                health = await pipeline_health(session, settings)
                print(health.model_dump_json(indent=2))
            elif action == "backfill":
                created = await enqueue_all_records(session, settings=settings)
                await session.commit()
                print(json.dumps({"enqueued": created}))
            elif action == "retry-dead":
                print((await retry_dead_jobs(session, now=now)).model_dump_json())
            else:
                for job_id in job_ids:
                    try:
                        result = await retry_job(session, uuid.UUID(job_id), now=now)
                    except (ValueError, JobNotFoundError, JobNotRetryableError) as exc:
                        print(f"{job_id}: {exc}", file=sys.stderr)
                        return 1
                    print(f"{job_id}: requeued {result.requeued}")
    finally:
        await engine.dispose()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldnexus.analyze", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="enqueue changed records and process due jobs")
    run.add_argument("--limit", type=int, default=None, help="jobs per batch")
    run.add_argument("--until-empty", action="store_true", help="repeat until no job is due")
    commands.add_parser("backfill", help="enqueue every stored record version")
    commands.add_parser("status", help="print pipeline health")
    retry = commands.add_parser("retry", help="retry failed or dead jobs")
    retry.add_argument("job_ids", nargs="*")
    retry.add_argument("--dead", action="store_true", help="retry every dead job")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "run":
        return asyncio.run(_run(settings, args.limit, args.until_empty))
    if args.command == "retry":
        if not args.dead and not args.job_ids:
            parser.error("retry needs job ids or --dead")
        action = "retry-dead" if args.dead else "retry"
        return asyncio.run(_with_session(settings, action, args.job_ids))
    return asyncio.run(_with_session(settings, args.command, []))


if __name__ == "__main__":
    sys.exit(main())
