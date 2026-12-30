"""Genie as an independent verifier: it recomputes revenue from the Unity Catalog copy of the data."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Protocol

from execution_memory.constants import COVERS_REVENUE
from execution_memory.execution.revenue import compare
from execution_memory.execution.sample_data import RevenueTable
from execution_memory.execution.tools import RunOutcome
from execution_memory.verification.base import VerificationResult

logger = logging.getLogger(__name__)

_QUESTION = (
    "Using the northstar_orders table, return monthly revenue by region for every month, with months "
    "in store time (created_at is UTC; store time is UTC{offset:+d} hours). Return exactly three "
    "columns: month as YYYY-MM, region, revenue rounded to 2 decimals."
)


class GenieClient(Protocol):
    """The part of GenieSpaceClient this verifier uses."""

    async def ask(self, question: str) -> dict[str, Any]: ...
    async def query_result(
        self, conversation_id: str, message_id: str, attachment_id: str
    ) -> dict[str, Any]: ...


class GenieRevenueCheck:
    def __init__(
        self, genie: GenieClient, space_id: str, finance: RevenueTable, utc_offset_hours: int
    ) -> None:
        self._genie = genie
        self._space_id = space_id
        self._finance = dict(finance)
        self._offset = utc_offset_hours

    @property
    def actor(self) -> str:
        return f"genie/{self._space_id}"

    def check(self, outcome: RunOutcome) -> VerificationResult:
        rows = asyncio.run(self._rows())
        if rows is None:
            return VerificationResult(self.actor, False, "Genie returned no table", COVERS_REVENUE)
        comparison = compare(rows, self._finance)
        matched = comparison.cells - len(comparison.mismatched)
        detail = f"Genie's totals match {matched} of {comparison.cells} cells"
        return VerificationResult(self.actor, comparison.matches, detail, COVERS_REVENUE)

    async def _rows(self) -> RevenueTable | None:
        message = await self._genie.ask(_QUESTION.format(offset=self._offset))
        if message.get("status") != "COMPLETED":
            logger.warning("Genie status %s", message.get("status"))
            return None
        for attachment in message.get("attachments") or []:
            if "query" in attachment:
                data = await self._genie.query_result(
                    message["conversation_id"], message["message_id"], attachment["attachment_id"]
                )
                return {(str(r[0]), str(r[1])): round(float(r[2]), 2) for r in data["rows"] if len(r) >= 3}
        return None
