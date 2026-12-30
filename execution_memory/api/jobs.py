"""Runs one job at a time (scripted runs or a conversation turn) and keeps its live progress for the UI."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from execution_memory.agents.graph import STAGES
from execution_memory.agents.observer import RunObserver
from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.state import StepInfo
from execution_memory.demo.runner import DemoRunner, RunRequest, new_run_id
from execution_memory.execution.trace import TraceEvent
from execution_memory.jsonable import jsonable
from execution_memory.okf.serialization import iso

logger = logging.getLogger(__name__)

STAGE_PENDING, STAGE_RUNNING, STAGE_DONE, STAGE_SKIPPED = "pending", "running", "done", "skipped"
TurnRunner = Callable[[str, str, ChatObserver], Any]


class JobBusy(RuntimeError):
    """Another job is still running; the sandbox and bundle are shared, so jobs never overlap."""


@dataclass
class LiveRun:
    run_id: str
    scenario: str
    use_memory: bool
    stages: dict[str, str]
    outputs: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: str = "running"


@dataclass
class LiveTurn:
    session_id: str
    question: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    answer: str = ""


@dataclass
class Job:
    id: str
    label: str
    kind: str
    status: str = "queued"
    error: str | None = None
    runs: list[LiveRun] = field(default_factory=list)
    turn: LiveTurn | None = None


def _live_run(run_id: str, scenario: str, use_memory: bool) -> LiveRun:
    live = LiveRun(run_id, scenario, use_memory, {s: STAGE_PENDING for s in STAGES})
    if not use_memory:
        live.stages["curate"] = STAGE_SKIPPED
    return live


class _RunProgress:
    """Writes stage changes and trace events of one execution run into the job."""

    def __init__(self, live: LiveRun, lock: threading.Lock) -> None:
        self._live = live
        self._lock = lock

    def stage_started(self, stage: str) -> None:
        with self._lock:
            self._live.stages[stage] = STAGE_RUNNING

    def stage_finished(self, stage: str, update: dict[str, Any]) -> None:
        with self._lock:
            self._live.stages[stage] = STAGE_DONE
            self._live.outputs[stage] = jsonable(update)

    def trace_event(self, event: TraceEvent) -> None:
        record = {
            "step": event.step,
            "kind": event.kind,
            "actor": event.actor,
            "summary": event.summary,
            "detail": jsonable(event.detail),
            "at": iso(event.at),
        }
        with self._lock:
            self._live.events.append(record)


class _TurnProgress:
    """Writes each agent call of a conversation turn into the job, and opens live runs for the engineer."""

    def __init__(self, job: Job, lock: threading.Lock) -> None:
        self._job = job
        self._lock = lock

    def step_started(self, node: str, info: StepInfo) -> None:
        with self._lock:
            self._job.turn.steps.append({"node": node, "status": STAGE_RUNNING, **jsonable(info)})

    def step_finished(self, node: str, info: StepInfo) -> None:
        with self._lock:
            step = next(s for s in reversed(self._job.turn.steps) if s["node"] == node)
            step.update({"status": STAGE_DONE, **jsonable(info)})
            for live in self._job.runs:
                live.status = "done" if live.status == "running" else live.status
            if node == "responder":
                self._job.turn.answer = str(info.get("output", ""))

    def run_observer(self, run_id: str, title: str) -> RunObserver:
        live = _live_run(run_id, title, True)
        with self._lock:
            self._job.runs.append(live)
        return _RunProgress(live, self._lock)


class JobManager:
    def __init__(self, runner: DemoRunner) -> None:
        self._runner = runner
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}
        self._active: str | None = None

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._active is not None

    def start_runs(self, label: str, requests: Sequence[RunRequest], reset_first: bool) -> Job:
        requests = list(requests)

        def work(job: Job) -> None:
            if reset_first:
                self._runner.reset()
            for request in requests:
                live = _live_run(new_run_id(), request.scenario, request.use_memory)
                with self._lock:
                    job.runs.append(live)
                self._runner.run(request, _RunProgress(live, self._lock), live.run_id)
                with self._lock:
                    live.status = "done"

        return self._launch(Job(uuid.uuid4().hex[:8], label, "runs"), work)

    def start_turn(self, turn_runner: TurnRunner, session_id: str, question: str) -> Job:
        job = Job(
            uuid.uuid4().hex[:8],
            f"Conversation: {question[:50]}",
            "chat",
            turn=LiveTurn(session_id, question),
        )
        return self._launch(job, lambda j: turn_runner(session_id, question, _TurnProgress(j, self._lock)))

    def snapshot(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return jsonable(job) if job else None

    def active_id(self) -> str | None:
        with self._lock:
            return self._active

    def guard(self, action: Callable[[], Any]) -> Any:
        """Run a state-changing action only while no job is running."""
        if self.busy:
            raise JobBusy("wait for the current run to finish")
        return action()

    def _launch(self, job: Job, work: Callable[[Job], None]) -> Job:
        with self._lock:
            if self._active is not None:
                raise JobBusy("a run or conversation turn is already in progress")
            self._jobs[job.id] = job
            self._active = job.id
        threading.Thread(target=self._work, args=(job, work), daemon=True).start()
        return job

    def _work(self, job: Job, work: Callable[[Job], None]) -> None:
        self._set(job, status="running")
        try:
            work(job)
            self._set(job, status="done")
        except Exception as exc:
            logger.exception("Job %s failed", job.id)
            with self._lock:
                for live in job.runs:
                    live.status = "failed" if live.status == "running" else live.status
            self._set(job, status="failed", error=f"{type(exc).__name__}: {exc}")
        finally:
            with self._lock:
                self._active = None

    def _set(self, job: Job, **changes: Any) -> None:
        with self._lock:
            for name, value in changes.items():
                setattr(job, name, value)
