"""Repository of conversations, one JSON file per session."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

_SESSION_ID = re.compile(r"^c-[0-9a-f]{8}$")


@dataclass
class Turn:
    question: str
    answer: str
    at: str
    steps: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Conversation:
    session_id: str
    title: str
    created_at: str
    turns: list[Turn] = field(default_factory=list)


class ConversationStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    @staticmethod
    def new_id() -> str:
        return f"c-{uuid.uuid4().hex[:8]}"

    def get(self, session_id: str) -> Conversation | None:
        path = self._path(session_id)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return Conversation(**{**data, "turns": [Turn(**t) for t in data["turns"]]})

    def all(self) -> list[Conversation]:
        if not self._root.exists():
            return []
        found = (self.get(p.stem) for p in self._root.glob("c-*.json"))
        return sorted((c for c in found if c), key=lambda c: c.created_at, reverse=True)

    def append(self, session_id: str, turn: Turn) -> Conversation:
        conversation = self.get(session_id) or Conversation(session_id, turn.question[:60], turn.at)
        conversation.turns.append(turn)
        self._root.mkdir(parents=True, exist_ok=True)
        self._path(session_id).write_text(
            json.dumps(asdict(conversation), indent=2, default=str), encoding="utf-8"
        )
        return conversation

    def history(self, session_id: str, turns: int) -> list[dict[str, str]]:
        conversation = self.get(session_id)
        recent = conversation.turns[-turns:] if conversation else []
        return [
            m
            for t in recent
            for m in ({"role": "user", "content": t.question}, {"role": "assistant", "content": t.answer})
        ]

    def _path(self, session_id: str) -> Path:
        if not _SESSION_ID.match(session_id):
            raise ValueError(f"not a conversation id: {session_id!r}")
        return self._root / f"{session_id}.json"
