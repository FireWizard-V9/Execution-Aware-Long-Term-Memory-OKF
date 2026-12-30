"""What the supervisor needs from every agent it can call."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from execution_memory.conversation.observer import ChatObserver
from execution_memory.conversation.state import ChatState

Node = Callable[[ChatState], dict[str, Any]]


class Specialist(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    def node(self, observer: ChatObserver) -> Node:
        """Returns notes, used and a `detail` dict that the graph hands to the observer."""
        ...
