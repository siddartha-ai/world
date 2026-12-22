"""Briefing tools (plugin API 1.1): permission, guard and labelling."""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from tests.unit.plugins.test_plugin_host import load, manifest, state
from worldnexus.modules.analysis.briefing import tool_findings
from worldnexus.plugins import (
    MAX_TOOL_FINDINGS,
    BriefingToolInput,
    Contributions,
    Finding,
    GuardedTool,
    Permission,
    Plugin,
    PluginHost,
    PluginState,
    host,
)
from worldnexus.plugins.testing import plugin_problems, sample_briefing, sample_event

pytestmark = pytest.mark.anyio

EVENT = sample_event(1)
BRIEFING = sample_briefing([EVENT])
FINDING = Finding(text="FIXTURE: one event.", event_ids=(EVENT.id,))


@dataclass
class Tool:
    # Any: tests also return answers of the wrong shape.
    answer: Callable[[BriefingToolInput], Any] = lambda _briefing: [FINDING]
    name: str = "fixture-tool"
    version: str = "1"
    title: str = "FIXTURE tool"
    calls: int = 0

    def analyze(self, briefing: BriefingToolInput) -> Any:
        self.calls += 1
        return self.answer(briefing)


def plugin(*tools: Any, permitted: bool = True) -> Plugin:
    permissions = {Permission.ANALYZE_EVENTS} if permitted else set()
    return Plugin(
        manifest(permissions=permissions, api_version="1.1"),
        contribute=lambda _settings: Contributions(tools=tools),
    )


def loaded(*tools: Any, permitted: bool = True) -> PluginHost:
    return load(("fixture-plugin", plugin(*tools, permitted=permitted)))


@pytest.mark.parametrize(
    ("tools", "permitted", "reason"),
    [
        ((Tool(),), False, "analyze_events"),
        ((Tool(), Tool()), True, "invalid or repeated"),
        ((Tool(name="Not A Name"),), True, "invalid or repeated"),
        ((Tool(title=""),), True, "title"),
        ((object(),), True, "lacks"),
    ],
)
def test_bad_tools_reject_the_plugin(tools: tuple[Any, ...], permitted: bool, reason: str) -> None:
    found, why = state(loaded(*tools, permitted=permitted))
    assert found is PluginState.FAILED
    assert why is not None and reason in why


async def test_findings_are_labelled_with_their_plugin() -> None:
    (finding,) = await tool_findings(loaded(Tool()).tools(), BRIEFING)
    assert (finding.plugin, finding.tool, finding.title) == (
        "fixture-plugin",
        "fixture-tool",
        "FIXTURE tool",
    )
    assert finding.event_ids == [EVENT.id]


async def test_an_empty_briefing_calls_no_tool() -> None:
    tool = Tool()
    assert await tool_findings(loaded(tool).tools(), sample_briefing()) == []
    assert tool.calls == 0


def _raise(_briefing: BriefingToolInput) -> Any:
    raise KeyError("a detail that must not be shown")


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (_raise, "raised KeyError"),
        (lambda _b: ["text"], "returned str, not Finding"),
        (lambda _b: None, "raised TypeError"),
        (lambda _b: [FINDING] * (MAX_TOOL_FINDINGS + 1), "more than 5 findings"),
        (
            lambda _b: [Finding(text="FIXTURE", event_ids=(uuid.UUID(int=99),))],
            "cited an event it was not given",
        ),
    ],
)
async def test_a_bad_answer_is_an_error_not_an_exception(
    answer: Callable[[BriefingToolInput], Any], error: str
) -> None:
    good = Tool(name="good")
    tools = loaded(Tool(answer), good).tools()
    outcome = await tools[0].analyze(BRIEFING)
    assert outcome.findings == ()
    assert outcome.error is not None and error in outcome.error
    # The other tool still contributes.
    assert [f.tool for f in await tool_findings(tools, BRIEFING)] == ["good"]


async def test_a_slow_tool_does_not_hold_up_the_briefing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host, "TOOL_TIMEOUT_SECONDS", 0.05)

    def slow(_briefing: BriefingToolInput) -> list[Finding]:
        time.sleep(0.5)
        return [FINDING]

    started = time.perf_counter()
    outcome = await GuardedTool("fixture-plugin", "1.0.0", Tool(slow)).analyze(BRIEFING)
    assert outcome.error == "took longer than 0.05 s"
    assert time.perf_counter() - started < 0.4


async def test_a_tool_that_keeps_failing_is_switched_off() -> None:
    tool = Tool(_raise)
    guard = GuardedTool("fixture-plugin", "1.0.0", tool)
    for _ in range(host.MAX_CONSECUTIVE_FAILURES + 2):
        outcome = await guard.analyze(BRIEFING)
    assert tool.calls == host.MAX_CONSECUTIVE_FAILURES
    assert outcome.error is not None and "switched off" in outcome.error


def test_the_testing_kit_reports_a_failing_tool() -> None:
    assert plugin_problems(plugin(Tool(lambda _b: []))) == []
    (problem,) = plugin_problems(plugin(Tool(_raise)))
    assert "fixture-tool" in problem and "KeyError" in problem
