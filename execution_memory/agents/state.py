"""The task a run works on and the state passed between the team's graph nodes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

from execution_memory.execution.dashboard import DashboardSpec
from execution_memory.memory.consolidator import ConsolidationReport, Scopes
from execution_memory.verification.base import VerificationResult


@dataclass(frozen=True)
class Task:
    key: str
    title: str
    scopes: Scopes
    text: str
    entities: tuple[str, ...]
    keywords: tuple[str, ...]
    checks: tuple[str, ...]
    dashboard: DashboardSpec


class RunState(TypedDict, total=False):
    task: str
    memory: str
    recalled: list[str]
    plan: str
    summary: str
    checks: list[VerificationResult]
    consolidation: ConsolidationReport | None
