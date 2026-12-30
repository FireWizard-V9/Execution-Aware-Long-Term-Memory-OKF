"""Fixed values of the OKF memory model; tunable values live in config.py."""

from __future__ import annotations

OKF_VERSION = "0.2"

# Concept types and how they appear in IDs and folders.
FACT = "fact"
DECISION = "decision"
EPISODE = "episode"
STRATEGY = "strategy"
PREFERENCE = "preference"
CONCEPT_TYPES = (FACT, DECISION, EPISODE, STRATEGY, PREFERENCE)
ID_PREFIX = {FACT: "fact", DECISION: "dec", EPISODE: "ep", STRATEGY: "strat", PREFERENCE: "pref"}
TYPE_FOLDER = {
    FACT: "facts",
    DECISION: "decisions",
    EPISODE: "episodes",
    STRATEGY: "strategies",
    PREFERENCE: "preferences",
}
# Types the extractor may propose; episodes are written by the consolidator itself.
EXTRACTABLE_TYPES = (FACT, DECISION, STRATEGY)

# OKF lifecycle status values.
STATUS_DRAFT = "draft"
STATUS_STABLE = "stable"
STATUS_DEPRECATED = "deprecated"

# OKF trust tiers, derived from the `verified` list.
TIER_UNVERIFIED = "unverified"
TIER_MACHINE = "machine-confirmed"
TIER_HUMAN = "human-reviewed"
TIER_RANK = {TIER_UNVERIFIED: 0, TIER_MACHINE: 1, TIER_HUMAN: 2}

# OKF actor convention.
HUMAN_PREFIX = "human:"
PROCESS_PREFIX = "process:"

# Bundle layout.
INDEX_FILE = "index.md"
PROJECTS_DIR = "projects"
AGENTS_DIR = "agents"
TRACE_DIR = "references/traces"

# Execution trace event kinds.
EVENT_TASK = "task"
EVENT_TOOL_CALL = "tool_call"
EVENT_TOOL_RESULT = "tool_result"
EVENT_TOOL_ERROR = "tool_error"
EVENT_DECISION = "decision"
EVENT_VERIFICATION = "verification"
EVIDENCE_EVENTS = (EVENT_TOOL_RESULT, EVENT_TOOL_ERROR, EVENT_DECISION, EVENT_VERIFICATION)

# Sample data shape.
REGIONS = ("North", "South", "East", "West")
SAMPLE_YEAR = 2026
BOUNDARY_ORDER_SHARE = 0.08
MIN_ORDER_AMOUNT = 5.0
MAX_ORDER_AMOUNT = 500.0
REVENUE_TOLERANCE = 0.01
CATEGORIES = ("Apparel", "Footwear", "Home", "Beauty", "Outdoor", "Electronics", "Toys", "Grocery")
MIN_PRODUCT_PRICE = 2.0
MAX_PRODUCT_PRICE = 900.0

# Simulated dashboard cost model.
DASHBOARD_BASE_SECONDS = 0.2
DASHBOARD_SECONDS_PER_ROW = 0.000075
DASHBOARD_CACHE_HIT_FACTOR = 10

# Verifier coverage: which concept keywords each independent check can confirm.
COVERS_LOAD = frozenset({"bulk-load", "load", "copy", "insert", "timeout"})
COVERS_REVENUE = frozenset({"revenue", "timezone", "utc", "month", "finance"})
COVERS_DASHBOARD = frozenset({"dashboard", "cache", "streamlit", "aggregate", "materialized-view"})

# The demo's systems and actors.
DATABASE_NAME = "analytics-db"
REQUESTER_ACTOR = "human:analytics-lead"

# Genie verifier setup: the Unity Catalog copy of the orders and its Genie space.
GENIE_SPACE_TITLE = "Execution Memory Revenue Check"
GENIE_ORDERS_TABLE = "northstar_orders"
UC_INSERT_BATCH_ROWS = 5000
STATEMENT_POLL_SECONDS = 3

# Chat model providers selectable with LLM_PROVIDER
PROVIDER_AUTO = "auto"
PROVIDER_DATABRICKS = "databricks"
PROVIDER_OPENROUTER = "openrouter"
