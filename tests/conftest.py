from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from execution_memory.okf.bundle import OkfBundle

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def fixed_clock() -> datetime:
    return NOW


@pytest.fixture
def bundle(tmp_path: Path) -> OkfBundle:
    return OkfBundle(
        tmp_path, "northstar-retail", {"projects/revenue-analytics": ("agents/data-eng-agent",)}, fixed_clock
    )
