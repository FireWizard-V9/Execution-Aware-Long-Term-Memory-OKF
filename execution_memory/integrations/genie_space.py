"""Asks one Databricks Genie space a question and reads its result rows, using only databricks-sdk."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)

_SPACE_ID = re.compile(r"^[a-f0-9]{32}$")
_ROW_LIMIT = 100


class GenieSpaceClient:
    """Bound to one space, so a model can never choose the space or the credentials."""

    def __init__(self, workspace: WorkspaceClient, space_id: str, wait_seconds: int) -> None:
        if not _SPACE_ID.fullmatch(space_id):
            raise ValueError("Genie space id must be a 32-character lowercase hexadecimal id")
        if wait_seconds <= 0:
            raise ValueError("wait_seconds must be positive")
        self._workspace = workspace
        self._space_id = space_id
        self._wait = timedelta(seconds=wait_seconds)

    async def ask(self, question: str) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("question must not be empty")
        try:
            message = await asyncio.to_thread(
                self._workspace.genie.start_conversation_and_wait,
                self._space_id,
                question,
                timeout=self._wait,
            )
        except TimeoutError:
            logger.warning("Genie did not answer within %s", self._wait)
            return {"status": "TIMED_OUT", "attachments": []}
        answer = message.as_dict()
        answer["message_id"] = answer.get("message_id") or answer.get("id")
        answer["deep_link"] = self._link(answer.get("conversation_id", ""))
        return answer

    async def query_result(self, conversation_id: str, message_id: str, attachment_id: str) -> dict[str, Any]:
        response = await asyncio.to_thread(
            self._workspace.genie.get_message_attachment_query_result,
            self._space_id,
            conversation_id,
            message_id,
            attachment_id,
        )
        statement = response.as_dict().get("statement_response") or {}
        manifest = statement.get("manifest") or {}
        rows = (statement.get("result") or {}).get("data_array") or []
        total = manifest.get("total_row_count")
        return {
            "columns": (manifest.get("schema") or {}).get("columns", []),
            "rows": rows[:_ROW_LIMIT],
            "truncated": bool(
                len(rows) > _ROW_LIMIT or manifest.get("truncated") or (total or 0) > len(rows)
            ),
        }

    def _link(self, conversation_id: str) -> str:
        host = (self._workspace.config.host or "").rstrip("/")
        return f"{host}/genie/spaces/{self._space_id}/conversations/{conversation_id}"
