"""Runs the independent checks on what the run produced and records them in the trace."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

from execution_memory.constants import EVENT_VERIFICATION
from execution_memory.execution.tools import RunOutcome
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.verification.base import VerificationResult, Verifier

logger = logging.getLogger(__name__)


class Reviewer:
    def __init__(self, verifiers: Mapping[str, Verifier]) -> None:
        self._verifiers = dict(verifiers)

    def review(
        self, outcome: RunOutcome, trace: ExecutionTrace, names: Sequence[str]
    ) -> list[VerificationResult]:
        """Run the checks the task asks for; a check that is not configured (e.g. Genie) is skipped."""
        results = []
        for verifier in (self._verifiers[n] for n in names if n in self._verifiers):
            result = self._run(verifier, outcome)
            trace.record(
                EVENT_VERIFICATION,
                result.actor,
                f"{'passed' if result.passed else 'failed'}: {result.detail}",
                {"passed": result.passed},
            )
            results.append(result)
        return results

    @staticmethod
    def _run(verifier: Verifier, outcome: RunOutcome) -> VerificationResult:
        try:
            return verifier.check(outcome)
        except Exception as exc:  # noqa: BLE001 - a broken remote verifier must not lose the run's memory
            logger.warning("Verifier %s could not run: %s", verifier.actor, exc)
            return VerificationResult(verifier.actor, False, f"could not run: {exc}", frozenset())
