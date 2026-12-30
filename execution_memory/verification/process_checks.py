"""Deterministic process checks: row count, finance reconciliation and dashboard load test."""

from __future__ import annotations

import sqlite3

from execution_memory.constants import COVERS_DASHBOARD, COVERS_LOAD, COVERS_REVENUE
from execution_memory.execution.revenue import RevenueMismatch, as_revenue_table, compare
from execution_memory.execution.sample_data import RevenueTable
from execution_memory.execution.sandbox import SqlSandbox
from execution_memory.execution.tools import RunOutcome
from execution_memory.okf.actors import process_actor
from execution_memory.verification.base import VerificationResult


class RowCountCheck:
    def __init__(self, sandbox: SqlSandbox) -> None:
        self._sandbox = sandbox

    @property
    def actor(self) -> str:
        return process_actor("row-count-check")

    def check(self, outcome: RunOutcome) -> VerificationResult:
        if not outcome.loaded_table or not outcome.loaded_dataset:
            return VerificationResult(self.actor, False, "no dataset was loaded", COVERS_LOAD)
        rows = self._sandbox.row_count(outcome.loaded_table)
        expected = self._sandbox.dataset(outcome.loaded_dataset).size
        detail = f"{rows:,} of {expected:,} {outcome.loaded_dataset} rows present"
        return VerificationResult(self.actor, rows == expected, detail, COVERS_LOAD)


class FinanceReconciliation:
    def __init__(self, sandbox: SqlSandbox, finance: RevenueTable) -> None:
        self._sandbox = sandbox
        self._finance = dict(finance)

    @property
    def actor(self) -> str:
        return process_actor("finance-reconciliation")

    def check(self, outcome: RunOutcome) -> VerificationResult:
        if not outcome.revenue_sql:
            return VerificationResult(
                self.actor, False, "no revenue query passed the finance check", COVERS_REVENUE
            )
        try:
            comparison = compare(as_revenue_table(self._sandbox.execute(outcome.revenue_sql)), self._finance)
        except (sqlite3.Error, RevenueMismatch) as exc:
            return VerificationResult(self.actor, False, f"re-run failed: {exc}", COVERS_REVENUE)
        detail = f"{comparison.cells - len(comparison.mismatched)} of {comparison.cells} cells match"
        return VerificationResult(self.actor, comparison.matches, detail, COVERS_REVENUE)


class DashboardLoadTest:
    @property
    def actor(self) -> str:
        return process_actor("dashboard-load-test")

    def check(self, outcome: RunOutcome) -> VerificationResult:
        result = outcome.dashboard
        if result is None:
            return VerificationResult(self.actor, False, "no dashboard was published", COVERS_DASHBOARD)
        detail = f"p95 {result.p95_seconds}s against a {result.budget_seconds}s budget"
        return VerificationResult(self.actor, result.within_budget, detail, COVERS_DASHBOARD)
