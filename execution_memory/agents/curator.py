"""Turns a finished run into OKF memory: LLM extraction, then grounded consolidation."""

from __future__ import annotations

from collections.abc import Sequence

from execution_memory.execution.trace import ExecutionTrace
from execution_memory.memory.consolidator import ConsolidationReport, Consolidator, Scopes
from execution_memory.memory.extractor import CandidateExtractor
from execution_memory.verification.base import VerificationResult


class Curator:
    def __init__(self, extractor: CandidateExtractor, consolidator: Consolidator) -> None:
        self._extractor = extractor
        self._consolidator = consolidator

    def curate(
        self,
        trace: ExecutionTrace,
        checks: Sequence[VerificationResult],
        entities: Sequence[str],
        known_ids: Sequence[str],
        applied_ids: Sequence[str],
        scopes: Scopes,
    ) -> ConsolidationReport:
        candidates = self._extractor.extract(trace, entities, known_ids)
        return self._consolidator.consolidate(trace, candidates, checks, applied_ids, scopes)
