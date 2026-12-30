"""Hooks that let the UI watch a conversation turn: each agent call, and any nested execution run."""

from __future__ import annotations

from typing import Protocol

from execution_memory.agents.observer import LoggingObserver, RunObserver
from execution_memory.conversation.state import StepInfo


class ChatObserver(Protocol):
    def step_started(self, node: str, info: StepInfo) -> None: ...

    def step_finished(self, node: str, info: StepInfo) -> None: ...

    def run_observer(self, run_id: str, title: str) -> RunObserver: ...


class NullChatObserver:
    """For callers that do not watch the turn, such as tests."""

    def step_started(self, node: str, info: StepInfo) -> None:
        return None

    def step_finished(self, node: str, info: StepInfo) -> None:
        return None

    def run_observer(self, run_id: str, title: str) -> RunObserver:
        return LoggingObserver()
