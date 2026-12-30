"""Compares a monthly revenue result with the finance reference."""

from __future__ import annotations

from dataclasses import dataclass

from execution_memory.constants import REVENUE_TOLERANCE
from execution_memory.execution.sample_data import RevenueTable
from execution_memory.execution.sandbox import QueryResult


class RevenueMismatch(ValueError):
    """The agent's numbers disagree with the finance report."""


@dataclass(frozen=True)
class RevenueComparison:
    cells: int
    mismatched: tuple[tuple[str, str, float, float], ...]

    @property
    def matches(self) -> bool:
        return not self.mismatched


def as_revenue_table(result: QueryResult) -> RevenueTable:
    if len(result.columns) != 3:
        raise RevenueMismatch(f"expected 3 columns (month, region, revenue), got {list(result.columns)}")
    return {(str(month), str(region)): round(float(total), 2) for month, region, total in result.rows}


def compare(actual: RevenueTable, expected: RevenueTable) -> RevenueComparison:
    keys = sorted(set(actual) | set(expected))
    mismatched = tuple(
        (month, region, actual.get((month, region), 0.0), expected.get((month, region), 0.0))
        for month, region in keys
        if abs(actual.get((month, region), 0.0) - expected.get((month, region), 0.0)) > REVENUE_TOLERANCE
    )
    return RevenueComparison(len(keys), mismatched)


def mismatch_message(comparison: RevenueComparison, utc_offset_hours: int) -> str:
    month, region, yours, finance = comparison.mismatched[0]
    return (
        f"Totals differ from the finance report in {len(comparison.mismatched)} of {comparison.cells} "
        f"month/region cells (e.g. {month} {region}: yours {yours:,.2f}, finance {finance:,.2f}). "
        f"Finance reports months in store time (UTC{utc_offset_hours:+d}:00); created_at is stored in UTC."
    )
