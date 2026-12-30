"""Concept IDs: {type}.{system}.{subject}[.{date}][.{session}], also used as file names."""

from __future__ import annotations

import re
from dataclasses import dataclass

from execution_memory.constants import ID_PREFIX

_PREFIX_TO_TYPE = {prefix: kind for kind, prefix in ID_PREFIX.items()}
_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def slug(text: str) -> str:
    value = _NOT_SLUG.sub("-", text.lower()).strip("-")
    if not value:
        raise ValueError(f"cannot build an ID part from {text!r}")
    return value


@dataclass(frozen=True)
class ConceptId:
    kind: str
    system: str
    subject: str
    date: str | None = None
    session: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ID_PREFIX:
            raise ValueError(f"unknown concept type {self.kind!r}")
        if self.date and not _DATE.match(self.date):
            raise ValueError(f"date must be YYYY-MM-DD, got {self.date!r}")

    @classmethod
    def build(
        cls, kind: str, system: str, subject: str, date: str | None = None, session: str | None = None
    ) -> ConceptId:
        return cls(kind, slug(system), slug(subject), date, slug(session) if session else None)

    @classmethod
    def parse(cls, text: str) -> ConceptId:
        parts = text.split(".")
        if len(parts) < 3 or parts[0] not in _PREFIX_TO_TYPE:
            raise ValueError(f"not a concept ID: {text!r}")
        kind, system, subject, *rest = parts
        date = rest[0] if rest and _DATE.match(rest[0]) else None
        session = rest[-1] if rest and not _DATE.match(rest[-1]) else None
        return cls(_PREFIX_TO_TYPE[kind], system, subject, date, session)

    def __str__(self) -> str:
        parts = [ID_PREFIX[self.kind], self.system, self.subject]
        parts += [p for p in (self.date, self.session) if p]
        return ".".join(parts)
