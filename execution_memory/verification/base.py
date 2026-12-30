"""The verifier interface every independent check implements."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from execution_memory.execution.tools import RunOutcome


@dataclass(frozen=True)
class VerificationResult:
    actor: str
    passed: bool
    detail: str
    covers: frozenset[str]  # concept keywords this check can confirm


class Verifier(Protocol):
    @property
    def actor(self) -> str: ...

    def check(self, outcome: RunOutcome) -> VerificationResult: ...
