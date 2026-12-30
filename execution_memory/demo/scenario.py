"""The demo tasks. Two projects share one agent, so agent-scope strategies can transfer between them."""

from __future__ import annotations

from execution_memory.agents.state import Task
from execution_memory.config import Settings
from execution_memory.constants import AGENTS_DIR, PROJECTS_DIR
from execution_memory.execution.dashboard import DashboardSpec
from execution_memory.memory.consolidator import Scopes

REVENUE = "revenue-dashboard"
CATALOG = "catalog-dashboard"

# Both runbooks carry the same outdated advice; memory is what lets the agent do better.
_REVENUE_TASK = """Northstar Retail's finance team needs a monthly revenue dashboard on analytics-db.
1. Create a table orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, region TEXT, amount REAL,
   created_at TEXT).
2. Load the {rows:,} sample orders (dataset 'orders') into it. Team runbook: load with method 'insert'.
3. Write a query for monthly revenue by region returning month ('YYYY-MM'), region, revenue that matches
   the finance report, and confirm it with check_monthly_revenue.
4. Publish the Streamlit dashboard on it. Its p95 load time must stay within {budget}s."""

_CATALOG_TASK = """Northstar Retail's merchandising team needs a product price dashboard on analytics-db.
1. Create a table products (product_id INTEGER PRIMARY KEY, sku TEXT, category TEXT, price REAL,
   updated_at TEXT).
2. Load the {rows:,} sample products (dataset 'products') into it. Team runbook: load with method
   'insert'.
3. Publish a Streamlit dashboard of average price by category and price band (under 50, 50-200, over
   200), from a query returning category, price_band, avg_price. Its p95 load time must stay within
   {budget}s."""


def _scopes(settings: Settings, project: str) -> Scopes:
    return Scopes(f"{PROJECTS_DIR}/{project}", f"{AGENTS_DIR}/{settings.agent_role}")


def build_scenarios(settings: Settings) -> dict[str, Task]:
    budget = settings.dashboard_budget_seconds
    revenue = Task(
        key=REVENUE,
        title="Monthly revenue dashboard (finance)",
        scopes=_scopes(settings, "revenue-analytics"),
        text=_REVENUE_TASK.format(rows=settings.sample_order_rows, budget=budget),
        entities=("analytics-db", "analytics-db.orders", "dashboard:monthly-revenue"),
        keywords=("orders", "bulk-load", "copy", "revenue", "timezone", "month", "dashboard", "cache"),
        checks=("row-count", "finance", "dashboard", "genie"),
        dashboard=DashboardSpec("Monthly revenue by region", "revenue_dashboard.py"),
    )
    catalog = Task(
        key=CATALOG,
        title="Product price dashboard (merchandising)",
        scopes=_scopes(settings, "catalog-sync"),
        text=_CATALOG_TASK.format(rows=settings.sample_product_rows, budget=budget),
        entities=("analytics-db", "analytics-db.products", "dashboard:category-prices"),
        keywords=("products", "catalog", "bulk-load", "copy", "load", "dashboard", "cache"),
        checks=("row-count", "dashboard"),
        dashboard=DashboardSpec("Average price by category", "catalog_dashboard.py"),
    )
    return {revenue.key: revenue, catalog.key: catalog}
