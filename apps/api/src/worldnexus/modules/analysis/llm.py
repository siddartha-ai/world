"""The provider-independent language model interface (ADR-0014, ADR-0024).

Nothing outside this file talks to a model service. Callers build an
:class:`LLMRequest`, get an :class:`LLMResponse` back, and validate the text
themselves (usually with :func:`parse_json_output` and a Pydantic model).

Providers:

- ``anthropic``: the Anthropic Messages API (``POST /v1/messages``).
- ``openai-compatible``: any server speaking ``POST /chat/completions`` in the
  OpenAI format, including local servers (Ollama, llama.cpp, vLLM, LM Studio).
- ``none`` (default): :func:`build_llm_provider` returns ``None`` and every
  caller uses its deterministic fallback.

Credentials come from settings, are sent only to the configured endpoint and
are never logged. Requests have explicit timeouts, a response size limit and
one retry on 429/5xx. Model text is untrusted output: callers validate it.
"""

import asyncio
import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final, Literal, Protocol

import httpx2
from pydantic import BaseModel, ValidationError

from worldnexus.core.settings import LLMProviderKind, Settings

logger = logging.getLogger(__name__)

ANTHROPIC_DEFAULT_BASE_URL: Final = "https://api.anthropic.com/v1"
ANTHROPIC_API_VERSION: Final = "2026-10-21"
MAX_RESPONSE_BYTES: Final = 2 * 1024 * 1024
_RETRY_STATUSES: Final = frozenset({429, 500, 502, 503, 504, 529})
_RETRY_DELAY_SECONDS: Final = 2.0


class LLMError(Exception):
    """The model could not produce a usable answer. Callers fall back to rules."""


class LLMUnavailableError(LLMError):
    """The provider could not be reached or answered with an error."""


class LLMResponseError(LLMError):
    """The provider answered, but not with usable text (refusal, truncation, bad JSON)."""


@dataclass(frozen=True, slots=True)
class LLMMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class LLMRequest:
    """One completion request. ``purpose`` names the caller in logs (never the content)."""

    system: str
    messages: tuple[LLMMessage, ...]
    purpose: str
    max_output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class LLMResponse:
    text: str
    provider: str
    model: str
    stop_reason: str | None
    input_tokens: int | None = None
    output_tokens: int | None = None
    raw_usage: Mapping[str, object] = field(default_factory=dict)


class LLMProvider(Protocol):
    """A configured model endpoint."""

    @property
    def kind(self) -> str: ...

    @property
    def model(self) -> str: ...

    async def complete(self, request: LLMRequest) -> LLMResponse: ...


class _HTTPProvider:
    """Shared HTTP plumbing: bounded responses, one retry, no secrets in logs."""

    kind_value: str = ""

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        headers: dict[str, str],
        timeout_seconds: float,
        max_output_tokens: int,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._headers = headers
        self._timeout = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._transport = transport

    @property
    def kind(self) -> str:
        return self.kind_value

    @property
    def model(self) -> str:
        return self._model

    def _limit(self, request: LLMRequest) -> int:
        return min(request.max_output_tokens or self._max_output_tokens, self._max_output_tokens)

    # Any: provider JSON bodies are plain dicts of JSON values.
    async def _post(self, path: str, body: dict[str, Any], purpose: str) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        async with httpx2.AsyncClient(
            timeout=httpx2.Timeout(self._timeout), transport=self._transport
        ) as client:
            for attempt in (1, 2):
                try:
                    response = await client.post(url, json=body, headers=self._headers)
                except httpx2.TimeoutException as exc:
                    msg = f"{self.kind} request timed out after {self._timeout}s"
                    raise LLMUnavailableError(msg) from exc
                except httpx2.HTTPError as exc:
                    msg = f"{self.kind} request failed: {type(exc).__name__}"
                    raise LLMUnavailableError(msg) from exc
                if response.status_code in _RETRY_STATUSES and attempt == 1:
                    logger.warning(
                        "llm request retried",
                        extra={
                            "provider": self.kind,
                            "purpose": purpose,
                            "status": response.status_code,
                        },
                    )
                    await asyncio.sleep(_RETRY_DELAY_SECONDS)
                    continue
                break
        if len(response.content) > MAX_RESPONSE_BYTES:
            msg = f"{self.kind} response exceeded {MAX_RESPONSE_BYTES} bytes"
            raise LLMResponseError(msg)
        if response.status_code >= 400:
            # The body may echo the request; report only the status and error type.
            error_type = _error_type(response)
            msg = f"{self.kind} answered HTTP {response.status_code} ({error_type})"
            raise LLMUnavailableError(msg)
        try:
            data = response.json()
        except ValueError as exc:
            msg = f"{self.kind} answered with invalid JSON"
            raise LLMResponseError(msg) from exc
        if not isinstance(data, dict):
            msg = f"{self.kind} answered with a non-object body"
            raise LLMResponseError(msg)
        return data


def _error_type(response: httpx2.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return "unknown"
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        value = error.get("type") or error.get("code")
        return str(value)[:100] if value else "unknown"
    return "unknown"


class AnthropicProvider(_HTTPProvider):
    """The Anthropic Messages API, by plain HTTPS (no SDK dependency, ADR-0024)."""

    kind_value = LLMProviderKind.ANTHROPIC.value

    async def complete(self, request: LLMRequest) -> LLMResponse:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._limit(request),
            "system": request.system,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        data = await self._post("/messages", body, request.purpose)
        stop_reason = data.get("stop_reason")
        if stop_reason == "refusal":
            msg = "the model declined the request"
            raise LLMResponseError(msg)
        if stop_reason == "max_tokens":
            msg = "the answer was cut off at the output token limit"
            raise LLMResponseError(msg)
        blocks = data.get("content")
        texts = [
            str(block.get("text", ""))
            for block in (blocks if isinstance(blocks, list) else [])
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        usage = _dict(data.get("usage"))
        return LLMResponse(
            text="".join(texts).strip(),
            provider=self.kind,
            model=str(data.get("model") or self.model),
            stop_reason=str(stop_reason) if stop_reason else None,
            input_tokens=_int(usage.get("input_tokens")),
            output_tokens=_int(usage.get("output_tokens")),
            raw_usage={k: v for k, v in usage.items() if isinstance(v, int | str)},
        )


class OpenAICompatibleProvider(_HTTPProvider):
    """Any ``/chat/completions`` server in the OpenAI format, hosted or local."""

    kind_value = LLMProviderKind.OPENAI_COMPATIBLE.value

    async def complete(self, request: LLMRequest) -> LLMResponse:
        messages = [{"role": "system", "content": request.system}]
        messages += [{"role": m.role, "content": m.content} for m in request.messages]
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._limit(request),
            "messages": messages,
        }
        data = await self._post("/chat/completions", body, request.purpose)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            msg = "the answer has no choices"
            raise LLMResponseError(msg)
        choice = choices[0]
        message = _dict(choice.get("message"))
        finish = choice.get("finish_reason")
        if finish == "length":
            msg = "the answer was cut off at the output token limit"
            raise LLMResponseError(msg)
        if finish == "content_filter" or message.get("refusal"):
            msg = "the model declined the request"
            raise LLMResponseError(msg)
        usage = _dict(data.get("usage"))
        return LLMResponse(
            text=str(message.get("content") or "").strip(),
            provider=self.kind,
            model=str(data.get("model") or self.model),
            stop_reason=str(finish) if finish else None,
            input_tokens=_int(usage.get("prompt_tokens")),
            output_tokens=_int(usage.get("completion_tokens")),
            raw_usage={k: v for k, v in usage.items() if isinstance(v, int | str)},
        )


def _dict(value: object) -> dict[str, Any]:  # Any: JSON values
    return value if isinstance(value, dict) else {}


def _int(value: object) -> int | None:
    return value if isinstance(value, int) else None


class LLMConfigurationError(ValueError):
    """The LLM settings are incomplete (e.g. a provider without a model)."""


def build_llm_provider(
    settings: Settings, *, transport: httpx2.AsyncBaseTransport | None = None
) -> LLMProvider | None:
    """The configured provider, or ``None`` when ``ANALYSIS_LLM_PROVIDER=none``.

    Raises :class:`LLMConfigurationError` when a provider is chosen but its
    model, key or endpoint is missing, so a misconfiguration is loud.
    """
    kind = settings.analysis_llm_provider
    if kind is LLMProviderKind.NONE:
        return None
    model = settings.analysis_llm_model.strip()
    if not model:
        msg = "ANALYSIS_LLM_MODEL must name a model when ANALYSIS_LLM_PROVIDER is set"
        raise LLMConfigurationError(msg)
    key = settings.analysis_llm_api_key.get_secret_value() if settings.analysis_llm_api_key else ""
    common: dict[str, Any] = {
        "model": model,
        "timeout_seconds": settings.analysis_llm_timeout_seconds,
        "max_output_tokens": settings.analysis_llm_max_output_tokens,
        "transport": transport,
    }
    if kind is LLMProviderKind.ANTHROPIC:
        if not key:
            msg = "ANALYSIS_LLM_API_KEY is required for the anthropic provider"
            raise LLMConfigurationError(msg)
        base = str(settings.analysis_llm_base_url or ANTHROPIC_DEFAULT_BASE_URL)
        headers = {
            "x-api-key": key,
            "anthropic-version": ANTHROPIC_API_VERSION,
            "content-type": "application/json",
        }
        return AnthropicProvider(base_url=base, headers=headers, **common)
    if settings.analysis_llm_base_url is None:
        msg = "ANALYSIS_LLM_BASE_URL is required for the openai-compatible provider"
        raise LLMConfigurationError(msg)
    headers = {"content-type": "application/json"}
    if key:
        headers["authorization"] = f"Bearer {key}"
    return OpenAICompatibleProvider(
        base_url=str(settings.analysis_llm_base_url), headers=headers, **common
    )


_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_json_output[ModelT: BaseModel](text: str, model: type[ModelT]) -> ModelT:
    """Validate a model's JSON answer against ``model``.

    Accepts the JSON object alone or inside one Markdown code fence; anything
    else is rejected rather than repaired.
    """
    candidate = text.strip()
    fenced = _FENCE.match(candidate)
    if fenced:
        candidate = fenced.group(1)
    try:
        return model.model_validate_json(candidate)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) or "<root>" for e in exc.errors()})
        msg = f"the answer does not match the expected JSON shape ({', '.join(fields)[:300]})"
        raise LLMResponseError(msg) from exc


def json_schema_text(model: type[BaseModel]) -> str:
    """The JSON schema of ``model``, compact, for prompts."""
    return json.dumps(model.model_json_schema(), separators=(",", ":"), sort_keys=True)


__all__ = [
    "ANTHROPIC_API_VERSION",
    "AnthropicProvider",
    "LLMConfigurationError",
    "LLMError",
    "LLMMessage",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "LLMResponseError",
    "LLMUnavailableError",
    "OpenAICompatibleProvider",
    "build_llm_provider",
    "json_schema_text",
    "parse_json_output",
]
