"""Runs a task with or without memory and turns the result into a saved RunReport."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from execution_memory.agents.graph import RunResult
from execution_memory.agents.observer import RunObserver
from execution_memory.agents.state import Task
from execution_memory.constants import EVENT_DECISION, EVENT_TOOL_CALL
from execution_memory.demo.records import MODE_BASELINE, MODE_MEMORY, CheckRecord, EventRecord, RunReport
from execution_memory.demo.scenario import CATALOG, REVENUE
from execution_memory.okf.serialization import iso

if TYPE_CHECKING:  # the container builds the runner's collaborators, so this import is for typing only
    from execution_memory.services.container import Services

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunRequest:
    scenario: str
    use_memory: bool


# Learn on one project, repeat it, then show the lesson transferring to a project that never failed.
PROOF_SEQUENCE: tuple[RunRequest, ...] = (
    RunRequest(REVENUE, True),
    RunRequest(REVENUE, True),
    RunRequest(CATALOG, False),
    RunRequest(CATALOG, True),
)


def _report(task: Task, mode: str, started: str, finished: str, result: RunResult) -> RunReport:
    state, trace = result.state, result.trace
    consolidation = state.get("consolidation")
    return RunReport(
        run_id=trace.session_id,
        scenario=task.key,
        title=task.title,
        project=task.scopes.project,
        mode=mode,
        started_at=started,
        finished_at=finished,
        recalled=tuple(state.get("recalled", [])),
        memory=state.get("memory", ""),
        plan=state.get("plan", ""),
        summary=state.get("summary", ""),
        tool_calls=trace.count(EVENT_TOOL_CALL),
        errors=tuple(str(e.detail.get("error", e.summary)) for e in trace.errors()),
        decisions=trace.count(EVENT_DECISION),
        checks=tuple(CheckRecord(c.actor, c.passed, c.detail) for c in state.get("checks", [])),
        written=consolidation.written if consolidation else (),
        rejected=consolidation.rejected if consolidation else (),
        credited=consolidation.credited if consolidation else (),
        episode=consolidation.episode if consolidation else None,
        events=tuple(
            EventRecord(e.step, e.kind, e.actor, e.summary, e.detail, iso(e.at)) for e in trace.events
        ),
    )


class DemoRunner:
    def __init__(self, services: Services) -> None:
        self._services = services

    def run(self, request: RunRequest, observer: RunObserver, run_id: str | None = None) -> RunReport:
        task = self._services.scenarios.get(request.scenario)
        if task is None:
            raise ValueError(f"unknown scenario {request.scenario!r}")
        # A fresh database each scripted run: only the memory bundle carries over.
        self._services.sandbox.reset()
        return self.run_task(task, request.use_memory, observer, run_id or new_run_id())

    def run_task(self, task: Task, use_memory: bool, observer: RunObserver, run_id: str) -> RunReport:
        """Run any task on the current database; conversation instructions build on earlier turns."""
        mode = MODE_MEMORY if use_memory else MODE_BASELINE
        logger.info("Starting %s run %s (%s)", task.key, run_id, mode)
        started = iso(self._services.clock())
        result = self._services.team.run(task, run_id, use_memory, observer)
        report = _report(task, mode, started, iso(self._services.clock()), result)
        self._services.history.save(report)
        return report

    def reset(self) -> None:
        self._services.bundle.reset()
        self._services.history.clear()
        self._services.sandbox.reset()

    def run_sequence(self, requests: Sequence[RunRequest], observer: RunObserver) -> list[RunReport]:
        return [self.run(r, observer) for r in requests]


def new_run_id() -> str:
    return f"s-{uuid.uuid4().hex[:6]}"
