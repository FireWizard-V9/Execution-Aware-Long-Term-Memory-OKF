from __future__ import annotations

from datetime import timedelta

from execution_memory.okf.bundle import OkfBundle
from execution_memory.okf.concept import Concept, Source, Verification
from execution_memory.okf.ids import ConceptId
from tests.conftest import NOW


def _decision() -> Concept:
    return Concept(
        id=ConceptId.build("decision", "analytics-db", "bulk-load-copy", "2026-12-22"),
        scope="projects/revenue-analytics",
        title="Load orders with COPY",
        status="stable",
        generated_by="data-eng-agent/1.0",
        generated_at=NOW,
        sections=(("Choice", "COPY"), ("Rationale", "INSERT timed out")),
        verified=(Verification("process:row-count-check", NOW),),
        sources=(Source("step-6", "/references/traces/s-1.md#step-6", "data-eng-agent/1.0"),),
        stale_after=NOW + timedelta(days=90),
        entities=("analytics-db.orders",),
        keywords=("bulk-load", "copy"),
    )


def test_save_and_read_back(bundle: OkfBundle) -> None:
    path = bundle.save(_decision())
    assert path.relative_to(bundle.root).as_posix() == (
        "projects/revenue-analytics/decisions/dec.analytics-db.bulk-load-copy.2026-12-22.md"
    )
    loaded = bundle.get("dec.analytics-db.bulk-load-copy.2026-12-22")
    assert loaded == _decision()
    text = path.read_text()
    assert "verified:" in text and "trust" not in text.split("---")[1]


def test_lookup_by_entity_glob_and_keyword(bundle: OkfBundle) -> None:
    bundle.save(_decision())
    assert len(bundle.find_by_entity("analytics-db.orders")) == 1
    assert len(bundle.find_by_glob("projects/*/decisions/dec.analytics-db.*")) == 1
    assert len(bundle.search_keywords({"copy"})) == 1
    index = (bundle.root / "projects/revenue-analytics/index.md").read_text()
    assert "dec.analytics-db.bulk-load-copy.2026-12-22" in index
