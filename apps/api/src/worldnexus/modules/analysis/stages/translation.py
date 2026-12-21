"""Stage 2b, translation: an English machine translation of non-English text (ADR-0039).

Runs only when a language model is configured and ``ANALYSIS_LLM_TRANSLATE``
is on, for text whose identified language is not English (``needs_translation``).
The translation is stored in ``analysis_translation``, labelled with the model
and prompt version and the outcome of its checks. Nothing downstream reads it:
classification, entities and evidence work on the original text, so a
translation can never alter what a source said.

A model failure does not fail the job: the stage is skipped with the reason,
because the original text is complete without a translation.
"""

import uuid
from typing import ClassVar

from pydantic import ValidationError

from worldnexus.modules.analysis.llm import LLMError
from worldnexus.modules.analysis.repository import TranslationRepository
from worldnexus.modules.analysis.stages.base import (
    StageContext,
    StageOutput,
    StageResult,
    StageSkipped,
)
from worldnexus.modules.analysis.stages.normalization import NormalizationOutput
from worldnexus.modules.analysis.translation import (
    PROMPT_VERSION,
    TARGET_LANGUAGE,
    needs_translation,
    translate,
)


class TranslationOutput(StageOutput):
    translation_id: str
    source_language: str
    target_language: str
    model_name: str
    prompt_version: str
    passed: bool
    reused: bool
    checks: dict[str, object]


class TranslationStage:
    name: ClassVar[str] = "translation"
    version: ClassVar[str] = "z1"
    output_model: ClassVar[type[StageOutput]] = TranslationOutput

    async def run(self, context: StageContext) -> StageResult:
        normalized = context.output("normalization", NormalizationOutput)
        if normalized is None or normalized.content_id is None:
            return StageResult("skipped", StageSkipped(reason="no normalized text"), "no text")
        if not needs_translation(normalized.language):
            return StageResult(
                "skipped",
                StageSkipped(reason=f"language {normalized.language} is not translated"),
                "not needed",
            )
        llm = context.llm
        if not context.settings.analysis_llm_translate or llm is None:
            return StageResult(
                "skipped",
                StageSkipped(reason="machine translation is off (ANALYSIS_LLM_TRANSLATE)"),
                "translation off",
            )
        repo = TranslationRepository(context.session)
        content_id = uuid.UUID(normalized.content_id)
        earlier = await repo.reusable(
            normalized_hash=normalized.normalized_hash,
            target_language=TARGET_LANGUAGE,
            prompt_version=PROMPT_VERSION,
            model_name=llm.model,
        )
        if earlier is not None:
            row = await repo.store(
                content_id=content_id,
                source_language=normalized.language,
                model_source_language=earlier.model_source_language,
                target_language=earlier.target_language,
                translated_text=earlier.translated_text,
                method=earlier.method,
                model_name=earlier.model_name,
                prompt_version=earlier.prompt_version,
                passed=earlier.passed,
                checks=earlier.checks,
                input_tokens=None,
                output_tokens=None,
            )
            reused = True
        else:
            try:
                result = await translate(
                    normalized.text,
                    language=normalized.language,
                    latin_source=normalized.language_method == "function_words",
                    llm=llm,
                )
            except (LLMError, ValidationError) as exc:
                reason = f"{type(exc).__name__}: {str(exc)[:300]}"
                return StageResult(
                    "skipped", StageSkipped(reason=reason), "model gave no usable translation"
                )
            row = await repo.store(
                content_id=content_id,
                source_language=result.source_language,
                model_source_language=result.model_source_language,
                target_language=result.target_language,
                translated_text=result.text,
                method="model",
                model_name=result.model_name[:200],
                prompt_version=result.prompt_version,
                passed=result.checks.passed,
                checks=result.checks.as_dict(),
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
            reused = False
        output = TranslationOutput(
            translation_id=str(row.id),
            source_language=row.source_language,
            target_language=row.target_language,
            model_name=row.model_name,
            prompt_version=row.prompt_version,
            passed=row.passed,
            reused=reused,
            checks=dict(row.checks),
        )
        verdict = "passed its checks" if row.passed else "failed a check"
        return StageResult(
            "succeeded",
            output,
            f"{row.source_language} -> {row.target_language} by {row.model_name}, {verdict}"
            + (" (reused)" if reused else ""),
        )


__all__ = ["TranslationOutput", "TranslationStage"]
