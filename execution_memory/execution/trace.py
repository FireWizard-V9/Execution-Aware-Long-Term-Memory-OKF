"""Layer 1 of extraction: every task, tool call, result, error and decision, captured as it happens."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from execution_memory.constants import EVENT_TOOL_ERROR, EVIDENCE_EVENTS
from execution_memory.okf.bundle import Clock
from execution_memory.okf.serialization import iso


@dataclass(frozen=True)
class TraceEvent:
    step: int
    kind: str
    actor: str
    summary: str
    detail: dict[str, Any]
    at: datetime


TraceListener = Callable[[TraceEvent], None]


class ExecutionTrace:
    def __init__(self, session_id: str, task: str, clock: Clock) -> None:
        self._session_id = session_id
        self._task = task
        self._clock = clock
        self._events: list[TraceEvent] = []
        self._listeners: list[TraceListener] = []

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def task(self) -> str:
        return self._task

    @property
    def events(self) -> tuple[TraceEvent, ...]:
        return tuple(self._events)

    def subscribe(self, listener: TraceListener) -> None:
        self._listeners.append(listener)

    def record(self, kind: str, actor: str, summary: str, detail: dict[str, Any] | None = None) -> TraceEvent:
        event = TraceEvent(len(self._events) + 1, kind, actor, summary, dict(detail or {}), self._clock())
        self._events.append(event)
        for listener in self._listeners:
            listener(event)
        return event

    def event(self, step: int) -> TraceEvent | None:
        return self._events[step - 1] if 0 < step <= len(self._events) else None

    def is_evidence(self, step: int) -> bool:
        found = self.event(step)
        return found is not None and found.kind in EVIDENCE_EVENTS

    def errors(self) -> tuple[TraceEvent, ...]:
        return tuple(e for e in self._events if e.kind == EVENT_TOOL_ERROR)

    def count(self, kind: str) -> int:
        return sum(1 for e in self._events if e.kind == kind)

    def to_text(self) -> str:
        """Compact form for prompts."""
        return "\n".join(
            f"step {e.step} [{e.kind}] {e.actor}: {e.summary} {json.dumps(e.detail, default=str)}"
            for e in self._events
        )

    def to_markdown(self) -> str:
        """Stored under references/traces/, so `#step-N` anchors resolve from concept sources."""
        lines = [f"---\ntype: trace\nsession: {self._session_id}\n---\n", f"# Trace {self._session_id}\n"]
        lines.append(f"Task: {self._task}\n")
        for e in self._events:
            lines.append(f"## step-{e.step}\n")
            lines.append(f"`{e.kind}` · {e.actor} · {iso(e.at)}\n")
            lines.append(f"{e.summary}\n")
            if e.detail:
                lines.append(f"```json\n{json.dumps(e.detail, indent=2, default=str)}\n```\n")
        return "\n".join(lines)
