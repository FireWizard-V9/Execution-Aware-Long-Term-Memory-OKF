"""Applies the trust rules: no self-verification, re-check after edits, gated strategies."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from execution_memory.constants import STATUS_DEPRECATED, STATUS_DRAFT, STATUS_STABLE, STRATEGY
from execution_memory.okf.actors import producer
from execution_memory.okf.concept import Concept, Verification


class SelfVerificationError(ValueError):
    """Raised when an actor tries to confirm a memory it wrote."""


class TrustPolicy:
    def __init__(self, strategy_min_episodes: int) -> None:
        if strategy_min_episodes < 1:
            raise ValueError("strategy_min_episodes must be at least 1")
        self._strategy_min_episodes = strategy_min_episodes

    def verify(self, concept: Concept, verification: Verification) -> Concept:
        if producer(verification.by) == producer(concept.generated_by):
            raise SelfVerificationError(
                f"{verification.by} cannot verify a memory written by {concept.generated_by}"
            )
        if any(v.by == verification.by for v in concept.verified):
            return concept
        return self.settle(replace(concept, verified=concept.verified + (verification,)))

    def revise(
        self, concept: Concept, sections: tuple[tuple[str, str], ...], by: str, at: datetime
    ) -> Concept:
        """New content means earlier checks no longer apply, so verification starts again."""
        if sections == concept.sections:
            return concept
        return self.settle(replace(concept, sections=sections, generated_by=by, generated_at=at, verified=()))

    def settle(self, concept: Concept) -> Concept:
        """Derive status: verified memories are stable, strategies also need enough episodes."""
        if concept.status == STATUS_DEPRECATED:
            return concept
        ready = bool(concept.verified)
        if concept.kind == STRATEGY:
            ready = ready and len(concept.supporting_episodes) >= self._strategy_min_episodes
        return replace(concept, status=STATUS_STABLE if ready else STATUS_DRAFT)

    @staticmethod
    def supersede(old: Concept, replacement_id: str) -> Concept:
        return replace(old, status=STATUS_DEPRECATED, superseded_by=replacement_id)
