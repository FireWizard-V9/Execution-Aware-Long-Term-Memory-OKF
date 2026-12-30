"""Finds relevant memory by entity and keyword, ranked by trust, and renders it for prompts."""

from __future__ import annotations

from collections.abc import Sequence

from execution_memory.constants import EPISODE, STATUS_STABLE, TIER_RANK
from execution_memory.okf.bundle import OkfBundle
from execution_memory.okf.concept import Concept


class MemoryRetriever:
    def __init__(self, bundle: OkfBundle, limit: int) -> None:
        self._bundle = bundle
        self._limit = limit

    def recall(
        self, entities: Sequence[str], keywords: Sequence[str], scopes: Sequence[str]
    ) -> list[Concept]:
        """Only the run's own scopes are searched, so one project's facts never leak into another."""
        found: dict[str, Concept] = {}
        for entity in entities:
            found.update({str(c.id): c for c in self._bundle.find_by_entity(entity)})
        found.update({str(c.id): c for c in self._bundle.search_keywords(set(keywords))})
        # Episodes are evidence for other memories, not guidance on their own.
        current = [c for c in found.values() if c.is_current and c.kind != EPISODE and c.scope in scopes]
        current.sort(
            key=lambda c: (TIER_RANK[c.trust_tier], c.status == STATUS_STABLE, c.generated_at), reverse=True
        )
        return current[: self._limit]

    @staticmethod
    def render(concepts: Sequence[Concept]) -> str:
        if not concepts:
            return "(no memory from earlier runs)"
        blocks = []
        for c in concepts:
            body = "\n".join(f"  {name}: {text}" for name, text in c.sections)
            blocks.append(f"- {c.id} [{c.kind}, {c.trust_tier}, {c.status}] {c.title}\n{body}")
        return "\n".join(blocks)

    def known_ids(self, scopes: Sequence[str]) -> list[str]:
        """IDs of current non-episode memories, so the extractor can merge instead of duplicating."""
        return [
            str(c.id) for c in self._bundle.all() if c.is_current and c.kind != EPISODE and c.scope in scopes
        ]
