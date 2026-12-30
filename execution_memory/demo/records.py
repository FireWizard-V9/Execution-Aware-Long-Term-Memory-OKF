"""Plain, JSON-ready records of one run, shared by the CLI, the history store and the UI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

MODE_MEMORY = "memory"
MODE_BASELINE = "baseline"


@dataclass(frozen=True)
class EventRecord:
    step: int
    kind: str
    actor: str
    summary: str
    detail: dict[str, Any]
    at: str


@dataclass(frozen=True)
class CheckRecord:
    actor: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class RunReport:
    run_id: str
    scenario: str
    title: str
    project: str
    mode: str
    started_at: str
    finished_at: str
    recalled: tuple[str, ...]
    memory: str
    plan: str
    summary: str
    tool_calls: int
    errors: tuple[str, ...]
    decisions: int
    checks: tuple[CheckRecord, ...]
    written: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]
    credited: tuple[str, ...]
    episode: str | None
    events: tuple[EventRecord, ...]

    @property
    def used_memory(self) -> bool:
        return self.mode == MODE_MEMORY and bool(self.recalled)

    @property
    def checks_passed(self) -> int:
        return sum(1 for c in self.checks if c.passed)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RunReport:
        return cls(
            **{
                **data,
                "recalled": tuple(data["recalled"]),
                "errors": tuple(data["errors"]),
                "checks": tuple(CheckRecord(**c) for c in data["checks"]),
                "written": tuple(data["written"]),
                "rejected": tuple(tuple(r) for r in data["rejected"]),
                "credited": tuple(data["credited"]),
                "events": tuple(EventRecord(**e) for e in data["events"]),
            }
        )
