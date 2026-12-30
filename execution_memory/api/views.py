"""Read models for the UI: concepts, the bundle tree, search results and run summaries."""

from __future__ import annotations

import fnmatch
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from execution_memory.constants import CONCEPT_TYPES, INDEX_FILE, TRACE_DIR, TYPE_FOLDER
from execution_memory.demo.records import RunReport
from execution_memory.okf.actors import producer
from execution_memory.okf.bundle import OkfBundle
from execution_memory.okf.concept import Concept
from execution_memory.okf.serialization import iso


def concept_summary(c: Concept) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "kind": c.kind,
        "scope": c.scope,
        "title": c.title,
        "status": c.status,
        "tier": c.trust_tier,
        "verifications": len(c.verified),
        "episodes": len(c.supporting_episodes),
        "path": f"{c.scope}/{TYPE_FOLDER[c.kind]}/{c.id}.md",
    }


def concept_detail(c: Concept, bundle: OkfBundle, everything: Sequence[Concept]) -> dict[str, Any]:
    path = bundle.root / c.scope / TYPE_FOLDER[c.kind] / f"{c.id}.md"
    return {
        **concept_summary(c),
        "generated": {"by": c.generated_by, "at": iso(c.generated_at)},
        "verified": [
            {"by": v.by, "at": iso(v.at), "self": producer(v.by) == producer(c.generated_by)}
            for v in c.verified
        ],
        "sources": [{"id": s.id, "resource": s.resource, "author": s.author} for s in c.sources],
        "stale_after": iso(c.stale_after) if c.stale_after else None,
        "superseded_by": c.superseded_by,
        "entities": list(c.entities),
        "keywords": list(c.keywords),
        "related": list(c.related),
        "supporting_episodes": list(c.supporting_episodes),
        "referenced_by": [str(o.id) for o in everything if str(c.id) in o.related and o.id != c.id],
        "sections": [{"name": n, "text": t} for n, t in c.sections],
        "markdown": path.read_text(encoding="utf-8") if path.is_file() else "",
    }


def bundle_tree(bundle: OkfBundle, concepts: Sequence[Concept]) -> dict[str, Any]:
    scopes: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for c in sorted(concepts, key=lambda c: str(c.id)):
        scopes.setdefault(c.scope, {}).setdefault(TYPE_FOLDER[c.kind], []).append(concept_summary(c))
    order = [TYPE_FOLDER[k] for k in CONCEPT_TYPES]
    traces = sorted(p.name for p in (bundle.root / TRACE_DIR).glob("*.md")) if bundle.root.exists() else []
    return {
        "tenant": bundle.root.name,
        "root": str(bundle.root),
        "scopes": [
            {
                "scope": scope,
                "index": f"{scope}/{INDEX_FILE}",
                "folders": [{"folder": f, "concepts": folders[f]} for f in order if f in folders],
            }
            for scope, folders in sorted(scopes.items())
        ],
        "traces": [f"{TRACE_DIR}/{name}" for name in traces],
    }


def search(bundle: OkfBundle, concepts: Sequence[Concept], query: str) -> list[dict[str, Any]]:
    """The three retrieval paths from the article: exact ID or entity, glob, then keyword."""
    q = query.strip()
    if not q:
        return []
    hits: dict[str, str] = {}
    for c in concepts:
        cid = str(c.id)
        if cid == q:
            hits[cid] = "exact id"
        elif q in c.entities:
            hits[cid] = "entity"
        elif any(ch in q for ch in "*?[") and fnmatch.fnmatch(f"{c.scope}/{TYPE_FOLDER[c.kind]}/{cid}.md", q):
            hits[cid] = "glob"
    for c in bundle.search_keywords(set(q.lower().split())):
        hits.setdefault(str(c.id), "keyword")
    by_id = {str(c.id): c for c in concepts}
    return [{**concept_summary(by_id[i]), "match": how} for i, how in hits.items() if i in by_id]


def run_summary(r: RunReport) -> dict[str, Any]:
    return {
        "run_id": r.run_id,
        "scenario": r.scenario,
        "title": r.title,
        "project": r.project,
        "mode": r.mode,
        "started_at": r.started_at,
        "finished_at": r.finished_at,
        "recalled": len(r.recalled),
        "used_memory": r.used_memory,
        "tool_calls": r.tool_calls,
        "failures": len(r.errors),
        "decisions": r.decisions,
        "checks_passed": r.checks_passed,
        "checks_total": len(r.checks),
        "written": len(r.written),
        "credited": len(r.credited),
    }


def bundle_file(bundle: OkfBundle, relative: str) -> Path:
    """Resolve a bundle-relative path, refusing anything outside the bundle."""
    root = bundle.root.resolve()
    path = (root / relative.lstrip("/")).resolve()
    if root not in path.parents or path.suffix != ".md" or not path.is_file():
        raise FileNotFoundError(relative)
    return path
