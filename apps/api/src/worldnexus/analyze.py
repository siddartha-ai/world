"""Manual control of the intelligence processing pipeline: ``python -m worldnexus.analyze``
(``make analyze``). Runs the same engine as the Celery task, in this process.

    python -m worldnexus.analyze run [--limit N]   # enqueue changed records, process one batch
    python -m worldnexus.analyze run --until-empty # ...and keep going while jobs are due
    python -m worldnexus.analyze backfill          # enqueue every stored record version
    python -m worldnexus.analyze status            # pipeline health as JSON
    python -m worldnexus.analyze retry --dead      # put every dead job back in the queue
    python -m worldnexus.analyze retry JOB_ID ...  # retry specific failed or dead jobs
    python -m worldnexus.analyze evaluate          # score the extraction rules on the eval set
    python -m worldnexus.analyze evaluate --model  # ...and the configured model (spends tokens)
    python -m worldnexus.analyze evaluate-multilingual  # language ID, country names (ADR-0039)
    python -m worldnexus.analyze evaluate-multilingual --model  # ...and translation (tokens)
    python -m worldnexus.analyze correlations      # re-evaluate expired event correlations
"""

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from worldnexus.core.logging import configure_logging
from worldnexus.core.settings import Settings, get_settings
from worldnexus.db.engine import create_async_db_engine
from worldnexus.db.session import create_async_session_factory
from worldnexus.modules.analysis import enqueue_all_records, run_pipeline
from worldnexus.modules.analysis.assisted import extract
from worldnexus.modules.analysis.correlation_service import reevaluate_expired
from worldnexus.modules.analysis.engine import configured_llm
from worldnexus.modules.analysis.evaluation import evaluate, load_eval_set, report_json
from worldnexus.modules.analysis.language import identify_language
from worldnexus.modules.analysis.multilingual_eval import (
    evaluate_multilingual,
    load_multilingual_set,
    multilingual_report_json,
)
from worldnexus.modules.analysis.service import (
    JobNotFoundError,
    JobNotRetryableError,
    pipeline_health,
    retry_dead_jobs,
    retry_job,
)
from worldnexus.modules.analysis.translation import Translation, translate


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


async def _with_session(
    settings: Settings, action: str, job_ids: Sequence[str], limit: int | None = None
) -> int:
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
            elif action == "correlations":
                checked = await reevaluate_expired(session, now=now, limit=limit or 200)
                await session.commit()
                print(json.dumps({"reevaluated": checked}))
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


# The synthetic evaluation set (ADR-0025); lives with the test fixtures.
DEFAULT_EVAL_SET = Path(__file__).resolve().parents[2] / "tests/fixtures/extraction_eval/cases.json"


async def _evaluate(settings: Settings, dataset: Path, use_model: bool, errors: bool) -> int:
    eval_set = load_eval_set(dataset)
    report = await evaluate(eval_set, lambda t: extract(t, llm=None), name="rule")
    print(report_json(report, with_errors=errors))
    if not use_model:
        return 0
    llm, problem = configured_llm(settings)
    if llm is None:
        print(f"no model configured: {problem or 'ANALYSIS_LLM_PROVIDER=none'}", file=sys.stderr)
        return 1
    model_report = await evaluate(
        eval_set, lambda t: extract(t, llm=llm), name=f"model:{llm.kind}:{llm.model}"
    )
    print(report_json(model_report, with_errors=errors))
    return 0


DEFAULT_MULTILINGUAL_SET = (
    Path(__file__).resolve().parents[2] / "tests/fixtures/multilingual_eval/cases.json"
)


async def _evaluate_multilingual(
    settings: Settings, dataset: Path, use_model: bool, errors: bool
) -> int:
    eval_set = load_multilingual_set(dataset)
    print(
        multilingual_report_json(
            await evaluate_multilingual(eval_set, name="rule"), with_errors=errors
        )
    )
    if not use_model:
        return 0
    llm, problem = configured_llm(settings)
    if llm is None:
        print(f"no model configured: {problem or 'ANALYSIS_LLM_PROVIDER=none'}", file=sys.stderr)
        return 1
    model = llm

    async def translator(text: str, language: str) -> Translation:
        latin = identify_language(text).script == "Latn"
        return await translate(text, language=language, latin_source=latin, llm=model)

    model_report = await evaluate_multilingual(
        eval_set,
        name=f"model:{llm.kind}:{llm.model}",
        translator=translator,
        translator_name=f"{llm.kind}:{llm.model}",
    )
    print(multilingual_report_json(model_report, with_errors=errors))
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
    correlations = commands.add_parser(
        "correlations", help="re-evaluate event correlations past their expiry"
    )
    correlations.add_argument("--limit", type=int, default=200, help="correlations to check")
    evaluate_ = commands.add_parser("evaluate", help="measure extraction on the evaluation set")
    evaluate_.add_argument("--dataset", type=Path, default=DEFAULT_EVAL_SET)
    evaluate_.add_argument("--model", action="store_true", help="also score the configured model")
    evaluate_.add_argument("--no-errors", action="store_true", help="omit per-case errors")
    multilingual = commands.add_parser(
        "evaluate-multilingual",
        help="measure language identification, country names and translation (ADR-0039)",
    )
    multilingual.add_argument("--dataset", type=Path, default=DEFAULT_MULTILINGUAL_SET)
    multilingual.add_argument(
        "--model", action="store_true", help="also translate with the configured model"
    )
    multilingual.add_argument("--no-errors", action="store_true", help="omit per-case errors")
    args = parser.parse_args(argv)

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "evaluate":
        return asyncio.run(_evaluate(settings, args.dataset, args.model, not args.no_errors))
    if args.command == "evaluate-multilingual":
        return asyncio.run(
            _evaluate_multilingual(settings, args.dataset, args.model, not args.no_errors)
        )
    if args.command == "run":
        return asyncio.run(_run(settings, args.limit, args.until_empty))
    if args.command == "retry":
        if not args.dead and not args.job_ids:
            parser.error("retry needs job ids or --dead")
        action = "retry-dead" if args.dead else "retry"
        return asyncio.run(_with_session(settings, action, args.job_ids))
    if args.command == "correlations":
        return asyncio.run(_with_session(settings, "correlations", [], args.limit))
    return asyncio.run(_with_session(settings, args.command, []))


if __name__ == "__main__":
    sys.exit(main())
