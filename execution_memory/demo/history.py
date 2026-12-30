"""Repository of finished run reports, one JSON file per run."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import asdict
from pathlib import Path

from execution_memory.demo.records import RunReport

logger = logging.getLogger(__name__)


class RunHistory:
    def __init__(self, runs_dir: Path) -> None:
        self._dir = runs_dir

    def save(self, report: RunReport) -> Path:
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._dir / f"{report.started_at.replace(':', '')}_{report.run_id}.json"
        path.write_text(json.dumps(asdict(report), indent=2, default=str), encoding="utf-8")
        return path

    def all(self) -> list[RunReport]:
        """Oldest first, so the order matches the order the runs happened."""
        if not self._dir.exists():
            return []
        return [
            RunReport.from_dict(json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(self._dir.glob("*.json"))
        ]

    def get(self, run_id: str) -> RunReport | None:
        return next((r for r in self.all() if r.run_id == run_id), None)

    def clear(self) -> None:
        if self._dir.exists():
            shutil.rmtree(self._dir)
            logger.info("Removed run history %s", self._dir)
