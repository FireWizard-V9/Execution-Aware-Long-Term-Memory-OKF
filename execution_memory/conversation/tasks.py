"""Turns a free-form instruction into a Task, with project, entities and checks inferred from its words."""

from __future__ import annotations

import re
from collections.abc import Mapping

from execution_memory.agents.state import Task
from execution_memory.constants import AGENTS_DIR, DATABASE_NAME, PROJECTS_DIR
from execution_memory.execution.dashboard import DashboardSpec
from execution_memory.memory.consolidator import Scopes

CHAT_SCENARIO = "chat"
WORKBENCH_PROJECT = "workbench"

_WORD = re.compile(r"[a-z][a-z0-9-]+")
_MIN_KEYWORD = 4
_STOP = {
    "with",
    "that",
    "this",
    "from",
    "into",
    "then",
    "what",
    "have",
    "show",
    "make",
    "each",
    "like",
    "please",
    "using",
    "also",
    "them",
    "their",
    "build",
    "create",
    "table",
    "data",
}
# Which project an instruction belongs to, judged by the data it mentions.
_PROJECT_HINTS = {
    "revenue-analytics": {"order", "orders", "revenue", "finance", "region", "regions", "month", "monthly"},
    "catalog-sync": {"product", "products", "catalog", "category", "categories", "price", "sku"},
}
_TABLE_HINTS = {
    "orders": {"order", "orders", "revenue"},
    "products": {"product", "products", "catalog", "sku"},
}
# Which independent checks can confirm the work an instruction asks for.
_CHECK_HINTS = {
    "row-count": {"load", "loads", "loading", "insert", "copy", "populate", "import", "sample"},
    "finance": {"revenue"},
    "genie": {"revenue"},
    "dashboard": {"dashboard", "streamlit", "chart", "publish"},
}


class InstructionTasks:
    def __init__(self, agent_role: str, dashboard_budget_seconds: float) -> None:
        self._agent_scope = f"{AGENTS_DIR}/{agent_role}"
        self._budget = dashboard_budget_seconds

    def build(self, instruction: str) -> Task:
        words = set(_WORD.findall(instruction.lower()))
        project = self._project(words)
        tables = [t for t, hints in _TABLE_HINTS.items() if words & hints]
        checks = tuple(name for name, hints in _CHECK_HINTS.items() if words & hints)
        text = (
            f"{instruction.strip()}\n\nWork on {DATABASE_NAME} (SQLite). Sample datasets you can load: "
            f"'orders' and 'products'. Any dashboard's p95 load time must stay within {self._budget}s."
        )
        return Task(
            key=CHAT_SCENARIO,
            title=instruction.strip()[:80],
            scopes=Scopes(f"{PROJECTS_DIR}/{project}", self._agent_scope),
            text=text,
            entities=(DATABASE_NAME, *(f"{DATABASE_NAME}.{t}" for t in tables)),
            keywords=tuple(sorted(w for w in words if len(w) >= _MIN_KEYWORD and w not in _STOP)),
            checks=checks,
            dashboard=DashboardSpec(instruction.strip()[:60], "chat_dashboard.py"),
        )

    @staticmethod
    def _project(words: set[str]) -> str:
        scores = {p: len(words & hints) for p, hints in _PROJECT_HINTS.items()}
        best = max(scores, key=lambda p: scores[p])
        return best if scores[best] else WORKBENCH_PROJECT

    @staticmethod
    def projects(scenarios: Mapping[str, Task]) -> list[str]:
        return sorted(
            {t.scopes.project for t in scenarios.values()} | {f"{PROJECTS_DIR}/{WORKBENCH_PROJECT}"}
        )
