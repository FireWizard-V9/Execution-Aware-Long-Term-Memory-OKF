"""Copy the sample orders to Unity Catalog and create the Genie space: python -m scripts.setup_genie_orders"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Iterator, Sequence
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

from execution_memory.config import DataSettings, load_data_settings
from execution_memory.constants import (
    GENIE_ORDERS_TABLE,
    GENIE_SPACE_TITLE,
    STATEMENT_POLL_SECONDS,
    UC_INSERT_BATCH_ROWS,
)
from execution_memory.execution.sample_data import Order, generate_orders

logger = logging.getLogger(__name__)

_RUNNING = (StatementState.PENDING, StatementState.RUNNING)
_INSTRUCTIONS = (
    "All data is synthetic. created_at is stored in UTC. Finance reports months in store time, which is "
    "UTC{offset:+d} hours, so shift created_at by that many hours before taking the month."
)
_QUESTIONS = ["What is monthly revenue by region in store time?", "How many orders are there per region?"]


def _execute(workspace: WorkspaceClient, warehouse_id: str, sql: str) -> None:
    result = workspace.statement_execution.execute_statement(statement=sql, warehouse_id=warehouse_id)
    while result.status.state in _RUNNING:
        time.sleep(STATEMENT_POLL_SECONDS)
        result = workspace.statement_execution.get_statement(result.statement_id)
    if result.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"SQL failed: {result.status.error}")


def _statements(table: str, orders: Sequence[Order]) -> Iterator[str]:
    yield (
        f"CREATE OR REPLACE TABLE {table} (order_id BIGINT, customer_id BIGINT, region STRING, "
        "amount DECIMAL(10,2), created_at TIMESTAMP)"
    )
    for start in range(0, len(orders), UC_INSERT_BATCH_ROWS):
        batch = orders[start : start + UC_INSERT_BATCH_ROWS]
        values = ", ".join(
            f"({o.order_id}, {o.customer_id}, '{o.region}', {o.amount}, TIMESTAMP '{o.created_at}')"
            for o in batch
        )
        yield f"INSERT INTO {table} VALUES {values}"


def _space_definition(table: str, offset: int) -> str:
    questions = [{"id": uuid.uuid4().hex, "question": [q]} for q in _QUESTIONS]
    definition: dict[str, Any] = {
        "version": 2,
        "config": {"sample_questions": sorted(questions, key=lambda q: q["id"])},
        "data_sources": {"tables": [{"identifier": table}]},
        "instructions": {
            "text_instructions": [{"id": uuid.uuid4().hex, "content": [_INSTRUCTIONS.format(offset=offset)]}]
        },
    }
    return json.dumps(definition)


def _sync_space(workspace: WorkspaceClient, settings: DataSettings, table: str) -> str:
    """Create the space, or point the existing one at the current table."""
    definition = _space_definition(table, settings.business_utc_offset_hours)
    for space in workspace.genie.list_spaces().spaces or []:
        if space.title == GENIE_SPACE_TITLE:
            workspace.genie.update_space(space.space_id, serialized_space=definition)
            return space.space_id
    created = workspace.genie.create_space(
        warehouse_id=settings.warehouse_id, serialized_space=definition, title=GENIE_SPACE_TITLE
    )
    return created.space_id


def main() -> None:
    settings = load_data_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    workspace = WorkspaceClient()
    table = f"{settings.catalog}.{settings.schema}.{GENIE_ORDERS_TABLE}"
    orders = generate_orders(
        settings.sample_order_rows, settings.sample_seed, settings.business_utc_offset_hours
    )
    for sql in _statements(table, orders):
        _execute(workspace, settings.warehouse_id, sql)
    logger.info("Loaded %d orders into %s", len(orders), table)
    logger.info("Add this to .env: GENIE_VERIFIER_SPACE_ID=%s", _sync_space(workspace, settings, table))


if __name__ == "__main__":
    main()
