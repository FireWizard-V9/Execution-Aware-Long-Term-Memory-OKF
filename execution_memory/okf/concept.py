"""One OKF concept: a fact, decision, episode, strategy or preference."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from execution_memory.constants import STATUS_DEPRECATED
from execution_memory.okf.actors import trust_tier
from execution_memory.okf.ids import ConceptId


@dataclass(frozen=True)
class Verification:
    by: str
    at: datetime


@dataclass(frozen=True)
class Source:
    id: str
    resource: str
    author: str


@dataclass(frozen=True)
class Concept:
    id: ConceptId
    scope: str
    title: str
    status: str
    generated_by: str
    generated_at: datetime
    sections: tuple[tuple[str, str], ...]
    verified: tuple[Verification, ...] = ()
    sources: tuple[Source, ...] = ()
    stale_after: datetime | None = None
    superseded_by: str | None = None
    entities: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    supporting_episodes: tuple[str, ...] = field(default=())

    @property
    def kind(self) -> str:
        return self.id.kind

    @property
    def trust_tier(self) -> str:
        return trust_tier(v.by for v in self.verified)

    @property
    def is_current(self) -> bool:
        return self.status != STATUS_DEPRECATED

    def section(self, name: str) -> str:
        return dict(self.sections).get(name, "")

    def summary(self) -> str:
        return " ".join(f"{name}: {text}" for name, text in self.sections)
