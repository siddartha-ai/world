"""The stage contract (ADR-0024).

A stage has a ``name``, a ``version`` and a Pydantic ``output_model``. Its
``run`` receives a :class:`StageContext` (the record, the events made from
it, earlier stages' outputs, a database session) and returns a
:class:`StageResult`. Stages are run in order by ``engine.py``, each in its own
transaction; a successful output is stored in ``analysis_stage_run`` and
reused when the job is retried, so a stage never runs twice for the same
content and version. Every stage's core logic is a pure function tested on
its own; ``run`` only adds storage.

Bump a stage's ``version`` whenever its output can change for the same input:
the pipeline version (part of the job's unique key) changes with it.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Literal, Protocol

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from worldnexus.core.settings import Settings
from worldnexus.modules.analysis.llm import LLMProvider
from worldnexus.modules.events import EventDigest
from worldnexus.modules.sources import RecordSnapshot


class StageOutput(BaseModel):
    """Base for stage outputs: immutable, strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


@dataclass(frozen=True, slots=True)
class StageContext:
    session: AsyncSession
    job_id: uuid.UUID
    record: RecordSnapshot
    events: tuple[EventDigest, ...]  # events linked to the record, read once per job
    outputs: Mapping[str, StageOutput]  # earlier stages' outputs, by stage name
    settings: Settings
    llm: LLMProvider | None
    now: datetime

    def output[OutT: StageOutput](self, stage: str, model: type[OutT]) -> OutT | None:
        value = self.outputs.get(stage)
        return value if isinstance(value, model) else None


@dataclass(frozen=True, slots=True)
class StageResult:
    status: Literal["succeeded", "skipped"]
    output: StageOutput
    summary: str


class Stage(Protocol):
    name: ClassVar[str]
    version: ClassVar[str]
    output_model: ClassVar[type[StageOutput]]

    async def run(self, context: StageContext) -> StageResult: ...


class StageSkipped(StageOutput):
    """Output of a stage that had nothing to do."""

    reason: str


__all__ = ["Stage", "StageContext", "StageOutput", "StageResult", "StageSkipped"]
