"""Hooks that let a caller watch a run live: stage changes and every trace event."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from execution_memory.execution.trace import TraceEvent

logger = logging.getLogger(__name__)


class RunObserver(Protocol):
    def stage_started(self, stage: str) -> None: ...

    def stage_finished(self, stage: str, update: dict[str, Any]) -> None: ...

    def trace_event(self, event: TraceEvent) -> None: ...


class LoggingObserver:
    """Progress for the CLI, at DEBUG for trace events so normal output stays short."""

    def stage_started(self, stage: str) -> None:
        logger.info("Stage %s started", stage)

    def stage_finished(self, stage: str, update: dict[str, Any]) -> None:
        logger.info("Stage %s finished", stage)

    def trace_event(self, event: TraceEvent) -> None:
        logger.debug("step %d [%s] %s", event.step, event.kind, event.summary)
