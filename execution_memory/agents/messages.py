"""Helpers for reading model messages."""

from __future__ import annotations

from typing import Any


def text_of(message: Any) -> str:
    """Return the visible text of a message, skipping reasoning blocks."""
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
