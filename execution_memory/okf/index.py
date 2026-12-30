"""Renders the index.md entry point of a bundle scope."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import yaml

from execution_memory.constants import CONCEPT_TYPES, OKF_VERSION, TYPE_FOLDER
from execution_memory.okf.concept import Concept
from execution_memory.okf.serialization import iso


def _line(concept: Concept) -> str:
    path = f"/{concept.scope}/{TYPE_FOLDER[concept.kind]}/{concept.id}.md"
    extra = (
        f" · {len(concept.supporting_episodes)} supporting episode(s)" if concept.supporting_episodes else ""
    )
    return f"- [{concept.id}]({path}) · {concept.status} · {concept.trust_tier}{extra}"


def render_scope_index(
    tenant: str, scope: str, concepts: Sequence[Concept], inherits: Sequence[str], updated: datetime
) -> str:
    front = {
        "type": "index",
        "okf_version": OKF_VERSION,
        "tenant": tenant,
        "scope": scope,
        "inherits": list(inherits),
        "updated": iso(updated),
    }
    parts = [f"---\n{yaml.safe_dump(front, sort_keys=False)}---\n", f"# {scope}\n"]
    for kind in CONCEPT_TYPES:
        members = sorted((c for c in concepts if c.kind == kind), key=lambda c: str(c.id))
        if members:
            parts.append(f"## {TYPE_FOLDER[kind].capitalize()}\n")
            parts.append("\n".join(_line(c) for c in members) + "\n")
    return "\n".join(parts)


def render_root_index(tenant: str, scopes: Sequence[str], updated: datetime) -> str:
    front = {"type": "index", "okf_version": OKF_VERSION, "tenant": tenant, "updated": iso(updated)}
    links = "\n".join(f"- [{s}](/{s}/index.md)" for s in sorted(scopes)) or "(no scopes yet)"
    return f"---\n{yaml.safe_dump(front, sort_keys=False)}---\n\n# {tenant} memory bundle\n\n{links}\n"
