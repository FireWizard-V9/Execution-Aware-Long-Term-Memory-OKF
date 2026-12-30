from __future__ import annotations

import pytest

from execution_memory.okf.ids import ConceptId


def test_round_trip_with_date_and_session() -> None:
    cid = ConceptId.build("episode", "Revenue Analytics", "2026-12-22", None, "s-1a2b")
    assert ConceptId.parse(str(cid)) == cid


def test_decision_id_is_typed_and_dated() -> None:
    cid = ConceptId.build("decision", "analytics-db", "Bulk load COPY", "2026-12-22")
    assert str(cid) == "dec.analytics-db.bulk-load-copy.2026-12-22"


def test_rejects_unknown_prefix() -> None:
    with pytest.raises(ValueError):
        ConceptId.parse("note.analytics-db.x")
