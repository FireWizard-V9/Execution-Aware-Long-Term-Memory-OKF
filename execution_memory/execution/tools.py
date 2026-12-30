"""The data-engineering agent's tools; every call and result is recorded in the trace."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal

from langchain_core.tools import BaseTool, StructuredTool

from execution_memory.constants import EVENT_DECISION, EVENT_TOOL_CALL, EVENT_TOOL_ERROR, EVENT_TOOL_RESULT
from execution_memory.execution.dashboard import DashboardPublisher, DashboardResult, DashboardSpec
from execution_memory.execution.revenue import RevenueMismatch, as_revenue_table, compare, mismatch_message
from execution_memory.execution.sample_data import RevenueTable
from execution_memory.execution.sandbox import QueryResult, SqlSandbox, StatementTimeout
from execution_memory.execution.trace import ExecutionTrace

_RECOVERABLE = (sqlite3.Error, StatementTimeout, RevenueMismatch, ValueError)


@dataclass(frozen=True)
class RunOutcome:
    """What the run produced, for the reviewer's independent checks."""

    loaded_dataset: str | None = None
    loaded_table: str | None = None
    loaded_rows: int = 0
    revenue_sql: str | None = None
    dashboard: DashboardResult | None = None


class DashboardOverBudget(ValueError):
    pass


class DataEngineeringToolkit:
    def __init__(
        self,
        sandbox: SqlSandbox,
        dashboard: DashboardPublisher,
        dashboard_spec: DashboardSpec,
        trace: ExecutionTrace,
        finance: RevenueTable,
        actor: str,
        result_rows: int,
        utc_offset_hours: int,
    ) -> None:
        self._sandbox = sandbox
        self._dashboard = dashboard
        self._dashboard_spec = dashboard_spec
        self._trace = trace
        self._finance = dict(finance)
        self._actor = actor
        self._result_rows = result_rows
        self._utc_offset_hours = utc_offset_hours
        self._outcome = RunOutcome()

    @property
    def outcome(self) -> RunOutcome:
        return replace(self._outcome)

    def tools(self) -> list[BaseTool]:
        return [
            StructuredTool.from_function(self.run_sql, name="run_sql", description=self.run_sql.__doc__),
            StructuredTool.from_function(
                self.load_sample_data, name="load_sample_data", description=self.load_sample_data.__doc__
            ),
            StructuredTool.from_function(
                self.check_monthly_revenue,
                name="check_monthly_revenue",
                description=self.check_monthly_revenue.__doc__,
            ),
            StructuredTool.from_function(
                self.publish_dashboard, name="publish_dashboard", description=self.publish_dashboard.__doc__
            ),
            StructuredTool.from_function(
                self.record_decision, name="record_decision", description=self.record_decision.__doc__
            ),
        ]

    def run_sql(self, sql: str) -> str:
        """Run one SQLite statement (DDL, DML or SELECT) on analytics-db and return the result rows."""
        return self._traced("run_sql", {"sql": sql}, lambda: self._format(self._sandbox.execute(sql)))

    def load_sample_data(self, dataset: str, table: str, method: Literal["insert", "copy"]) -> str:
        """Load a sample dataset into an existing table whose columns match it. Datasets: 'orders'
        (order_id, customer_id, region, amount, created_at) and 'products' (product_id, sku, category,
        price, updated_at). method 'insert' sends one INSERT per row; 'copy' streams all rows in one
        statement, like PostgreSQL COPY."""

        def load() -> str:
            rows = self._sandbox.load(dataset, table, method)
            self._outcome = replace(
                self._outcome, loaded_dataset=dataset, loaded_table=table, loaded_rows=rows
            )
            return f"Loaded {rows:,} {dataset} rows into {table} using {method}."

        return self._traced("load_sample_data", {"dataset": dataset, "table": table, "method": method}, load)

    def check_monthly_revenue(self, sql: str) -> str:
        """Check a monthly revenue query against the finance report. The query must return exactly
        three columns: month ('YYYY-MM'), region, revenue."""

        def check() -> str:
            comparison = compare(as_revenue_table(self._sandbox.execute(sql)), self._finance)
            if not comparison.matches:
                raise RevenueMismatch(mismatch_message(comparison, self._utc_offset_hours))
            self._outcome = replace(self._outcome, revenue_sql=sql)
            return f"All {comparison.cells} month/region totals match the finance report."

        return self._traced("check_monthly_revenue", {"sql": sql}, check)

    def publish_dashboard(self, sql: str, cache: bool) -> str:
        """Publish the Streamlit dashboard for a query returning three columns (x, series, value), then
        load-test it. cache=True wraps the query in st.cache_data."""

        def publish() -> str:
            result = self._dashboard.publish(sql, cache, self._dashboard_spec)
            self._outcome = replace(self._outcome, dashboard=result)
            if not result.within_budget:
                raise DashboardOverBudget(
                    f"Dashboard p95 load time is {result.p95_seconds}s, over the {result.budget_seconds}s "
                    f"budget: each refresh scans {result.scanned_rows:,} rows."
                )
            return (
                f"Dashboard published at {result.app_path.name}; p95 load {result.p95_seconds}s "
                f"(budget {result.budget_seconds}s, {result.scanned_rows:,} rows scanned per refresh)."
            )

        return self._traced("publish_dashboard", {"sql": sql, "cache": cache}, publish)

    def record_decision(self, choice: str, alternatives: list[str], rationale: str) -> str:
        """Record a decision at the moment you make it: what you chose, what else you considered and why.
        Call this before acting on any non-obvious choice, especially after a failure."""
        event = self._trace.record(
            EVENT_DECISION, self._actor, choice, {"alternatives": alternatives, "rationale": rationale}
        )
        return f"Decision recorded at step {event.step}."

    def _traced(self, tool: str, args: dict[str, Any], action: Callable[[], str]) -> str:
        self._trace.record(EVENT_TOOL_CALL, self._actor, tool, args)
        try:
            result = action()
        except _RECOVERABLE as exc:
            # Returned to the agent so it can recover; the trace keeps the failure as evidence.
            event = self._trace.record(EVENT_TOOL_ERROR, self._actor, f"{tool} failed", {"error": str(exc)})
            return f"ERROR (step {event.step}): {exc}"
        event = self._trace.record(EVENT_TOOL_RESULT, self._actor, f"{tool} succeeded", {"result": result})
        return f"(step {event.step}) {result}"

    def _format(self, result: QueryResult) -> str:
        if not result.columns:
            return "OK"
        shown = result.rows[: self._result_rows]
        more = f"\n... {len(result.rows) - len(shown)} more rows" if len(result.rows) > len(shown) else ""
        return f"columns: {list(result.columns)}\n" + "\n".join(str(r) for r in shown) + more
