"""Data engineer: hands a conversational instruction to the execution-aware team and reports the run."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.state import ChatState
from execution_memory.conversation.tasks import InstructionTasks
from execution_memory.demo.records import RunReport
from execution_memory.demo.runner import DemoRunner, new_run_id


class DataEngineerSpecialist:
    name = "data_engineer"
    description = (
        "does hands-on data engineering on analytics-db: create tables, load the sample 'orders' or "
        "'products' datasets, write and check SQL (including monthly revenue against finance), publish "
        "Streamlit dashboards. It recalls execution memory first and learns from every run; give it one "
        "concrete, self-contained instruction"
    )

    def __init__(self, runner: DemoRunner, tasks: InstructionTasks) -> None:
        self._runner = runner
        self._tasks = tasks

    def node(self, observer: ChatObserver) -> Callable[[ChatState], dict[str, Any]]:
        def run(state: ChatState) -> dict[str, Any]:
            instruction = state["task"] or state["question"]
            task = self._tasks.build(instruction)
            run_id = new_run_id()
            report = self._runner.run_task(task, True, observer.run_observer(run_id, task.title), run_id)
            return {
                "notes": [f"[{self.name}] {_note(report)}"],
                "used": [self.name],
                "detail": {
                    "task": instruction,
                    "output": report.summary,
                    "run_id": run_id,
                    "project": report.project,
                    "recalled": list(report.recalled),
                    "failures": list(report.errors),
                    "checks": [
                        {"actor": c.actor, "passed": c.passed, "detail": c.detail} for c in report.checks
                    ],
                    "written": list(report.written),
                    "tool_calls": report.tool_calls,
                },
            }

        return run


def _note(report: RunReport) -> str:
    checks = "; ".join(f"{c.actor} {'passed' if c.passed else 'failed'} ({c.detail})" for c in report.checks)
    failures = "; ".join(e[:160] for e in report.errors) or "none"
    return (
        f"{report.summary}\nRun {report.run_id} in {report.project}: {report.tool_calls} tool calls, "
        f"failures: {failures}. Checks: {checks or 'none applied'}. "
        f"Memory recalled: {', '.join(report.recalled) or 'none'}. "
        f"Memory written: {', '.join(report.written) or 'none'}."
    )
