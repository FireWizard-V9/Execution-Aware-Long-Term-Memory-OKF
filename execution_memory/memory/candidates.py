"""Candidate memories proposed by the extractor, before any are trusted."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from execution_memory.constants import EXTRACTABLE_TYPES

logger = logging.getLogger(__name__)

_JSON_ARRAY = re.compile(r"\[.*\]", re.DOTALL)


@dataclass(frozen=True)
class Candidate:
    kind: str
    system: str
    subject: str
    title: str
    sections: tuple[tuple[str, str], ...]
    entities: tuple[str, ...]
    keywords: tuple[str, ...]
    source_steps: tuple[int, ...]


def _candidate(item: dict[str, Any]) -> Candidate:
    kind = str(item["type"]).lower()
    if kind not in EXTRACTABLE_TYPES:
        raise ValueError(f"type {kind!r} cannot be extracted")
    sections = item.get("sections") or {}
    if not isinstance(sections, dict) or not sections:
        raise ValueError("sections must be a non-empty object")
    return Candidate(
        kind=kind,
        system=str(item["system"]),
        subject=str(item["subject"]),
        title=str(item["title"]),
        sections=tuple((str(k), str(v)) for k, v in sections.items()),
        entities=tuple(str(e) for e in item.get("entities") or ()),
        keywords=tuple(str(k).lower() for k in item.get("keywords") or ()),
        source_steps=tuple(int(s) for s in item.get("source_steps") or ()),
    )


def parse_candidates(text: str) -> list[Candidate]:
    """Parse the extractor's JSON; malformed entries are logged and skipped, never guessed at."""
    match = _JSON_ARRAY.search(text)
    if not match:
        logger.warning("Extractor reply held no JSON array")
        return []
    try:
        items = json.loads(match.group())
    except json.JSONDecodeError as exc:
        logger.warning("Extractor reply was not valid JSON: %s", exc)
        return []
    candidates: list[Candidate] = []
    for item in items if isinstance(items, list) else []:
        try:
            candidates.append(_candidate(item))
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Skipped malformed candidate %s: %s", item, exc)
    return candidates
