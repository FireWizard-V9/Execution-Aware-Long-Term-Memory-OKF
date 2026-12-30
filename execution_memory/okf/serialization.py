"""Reads and writes a concept as Markdown with YAML frontmatter."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import yaml

from execution_memory.okf.concept import Concept, Source, Verification
from execution_memory.okf.ids import ConceptId

_FENCE = "---"


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _moment(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value))


def _frontmatter(concept: Concept) -> dict[str, Any]:
    front: dict[str, Any] = {
        "type": concept.kind,
        "title": concept.title,
        "status": concept.status,
        "generated": {"by": concept.generated_by, "at": iso(concept.generated_at)},
    }
    if concept.verified:
        front["verified"] = [{"by": v.by, "at": iso(v.at)} for v in concept.verified]
    if concept.sources:
        front["sources"] = [{"id": s.id, "resource": s.resource, "author": s.author} for s in concept.sources]
    if concept.stale_after:
        front["stale_after"] = iso(concept.stale_after)
    if concept.superseded_by:
        front["superseded_by"] = concept.superseded_by
    # Extensions beyond OKF's core fields, allowed because only `type` is required.
    for key in ("entities", "keywords", "related", "supporting_episodes"):
        if getattr(concept, key):
            front[key] = list(getattr(concept, key))
    return front


def to_markdown(concept: Concept) -> str:
    front = yaml.safe_dump(_frontmatter(concept), sort_keys=False, allow_unicode=True, width=1000)
    body = "\n".join(f"## {name}\n\n{text.strip()}\n" for name, text in concept.sections)
    return f"{_FENCE}\n{front}{_FENCE}\n\n# {concept.title}\n\n{body}"


def _sections(body: str) -> tuple[tuple[str, str], ...]:
    sections: list[tuple[str, str]] = []
    for block in body.split("\n## ")[1:]:
        name, _, text = block.partition("\n")
        sections.append((name.strip(), text.strip()))
    return tuple(sections)


def from_markdown(text: str, concept_id: ConceptId, scope: str) -> Concept:
    _, front_text, body = text.split(f"{_FENCE}\n", 2)
    front = yaml.safe_load(front_text)
    stale = front.get("stale_after")
    verified = front.get("verified") or []
    if isinstance(verified, dict):
        verified = [verified]  # OKF allows a single mapping for one verifier
    return Concept(
        id=concept_id,
        scope=scope,
        title=front["title"],
        status=front.get("status", "stable"),
        generated_by=front["generated"]["by"],
        generated_at=_moment(front["generated"]["at"]),
        sections=_sections(body),
        verified=tuple(Verification(v["by"], _moment(v["at"])) for v in verified),
        sources=tuple(
            Source(s["id"], s["resource"], s.get("author", "")) for s in front.get("sources") or []
        ),
        stale_after=_moment(stale) if stale else None,
        superseded_by=front.get("superseded_by"),
        entities=tuple(front.get("entities") or ()),
        keywords=tuple(front.get("keywords") or ()),
        related=tuple(front.get("related") or ()),
        supporting_episodes=tuple(front.get("supporting_episodes") or ()),
    )
