from __future__ import annotations

from pathlib import Path

import pytest

from execution_memory.execution.datasets import dataset_of
from execution_memory.execution.revenue import as_revenue_table, compare
from execution_memory.execution.sample_data import finance_revenue, generate_orders
from execution_memory.execution.sandbox import SqlSandbox, StatementTimeout

OFFSET = -5
DDL = (
    "CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, region TEXT, amount REAL, "
    "created_at TEXT)"
)


@pytest.fixture
def sandbox(tmp_path: Path) -> SqlSandbox:
    orders = dataset_of("orders", generate_orders(2000, 7, OFFSET))
    box = SqlSandbox(tmp_path / "a.db", {"orders": orders}, insert_timeout_rows=500)
    box.reset()
    box.execute(DDL)
    return box


def test_row_by_row_insert_times_out_and_rolls_back(sandbox: SqlSandbox) -> None:
    with pytest.raises(StatementTimeout):
        sandbox.load("orders", "orders", "insert")
    assert sandbox.row_count("orders") == 0


def test_copy_loads_every_row(sandbox: SqlSandbox) -> None:
    assert sandbox.load("orders", "orders", "copy") == 2000


def test_utc_months_disagree_with_finance_until_shifted(sandbox: SqlSandbox) -> None:
    sandbox.load("orders", "orders", "copy")
    finance = finance_revenue(generate_orders(2000, 7, OFFSET), OFFSET)
    utc = "SELECT strftime('%Y-%m', created_at), region, SUM(amount) FROM orders GROUP BY 1, 2"
    shifted = (
        "SELECT strftime('%Y-%m', created_at, '-5 hours'), region, SUM(amount) FROM orders GROUP BY 1, 2"
    )
    assert not compare(as_revenue_table(sandbox.execute(utc)), finance).matches
    assert compare(as_revenue_table(sandbox.execute(shifted)), finance).matches


def test_unknown_dataset_is_refused(sandbox: SqlSandbox) -> None:
    with pytest.raises(ValueError):
        sandbox.load("customers", "orders", "copy")
