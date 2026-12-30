# Execution-aware memory: demo

This demo proves the idea in the article *Execution-aware long-term memory in AI agents*. A team of
agents does a real data-engineering job: it creates an orders table, loads 200k rows, matches monthly
revenue to the finance report and publishes a Streamlit dashboard. It also learns from how the job went.

What it learns is stored as an **OKF v0.2 bundle**: plain markdown files with YAML frontmatter, one
concept per file. The next run reads that memory before it plans.

This folder is self-contained: its own LangGraph agents, memory pipeline, OKF bundle, Genie client and
UI, with its own `requirements.txt`. It does not import anything from `agentbricks`.

## The UI: proving the claims

```bash
.venv/bin/python -m execution_memory serve     # http://127.0.0.1:8765
```

| Tab | What it shows |
| --- | --- |
| **Proof** | One button runs the 4-run proof sequence. Ten claims are scored (proven / mixed / not yet / failed) by `demo/claims.py` from the files and run reports on disk, with the evidence behind each verdict and with-vs-without-memory bars per task. |
| **Conversation** | Chat with the team. A supervisor routes each message to the data engineer (the execution-aware team, with memory), the Genie agent (HR data, the same space as `agentbricks`) or the memory analyst (answers only from the OKF bundle), then a responder replies. The side panel shows every hop live: what was recalled, who was called with which task and why, the Genie SQL and rows, the memory tools used, and the nested run with its checks and the memory it wrote. |
| **Run & watch** | Run either task with memory or as a no-memory baseline. The five graph stages light up live, the execution trace streams step by step, and each stage's output (recalled memory, plan, summary, checks, what was written or rejected) is one click away. |
| **Memory bundle** | The OKF bundle as a tree (scopes → type folders → concepts, plus `index.md` and traces). Search by exact ID, entity, glob or keyword. Each concept shows trust and provenance, its sections, and sources that open the trace at the cited `#step-N`. Approve it as a human, or edit it and watch verification reset. |
| **Run history** | Every saved run: the memory it was given, its plan, full trace, checks and what it produced. |
| **How it works** | The extraction layers, memory types, trust rules, bundle layout, and what is real vs simulated. |

The proof sequence (`demo/runner.py`):
1. Revenue task with memory, starting from an empty bundle (cold start).
2. The same task again (warm run).
3. A **different project** (product catalog) as a baseline with memory off.
4. That catalog project with memory on.

Step 4 can only benefit from **agent-scope strategies**, because project facts stay in their own
project. That is how the demo shows that lessons transfer while knowledge stays isolated.

Deep links: `#concept=<id>`, `#run=<run-id>`.

### Conversation flow (`execution_memory/conversation/`)

```
you → recall memory → supervisor ⇄ {data_engineer | genie_agent | memory_analyst} → responder → you
```

Each agent is called at most once per turn and at most `CHAT_MAX_AGENT_CALLS` in total. The last
`CHAT_HISTORY_TURNS` turns are given as context. A new instruction to the data engineer becomes a task
in the project its words point to (`revenue-analytics`, `catalog-sync`, or `workbench`). It reads that
project's memory plus the agent scope, and what it learns is written back like any other run.
Conversations are saved under `CONVERSATIONS_DIR`.

## What one run does

```
recall ──> plan ──> engineer ──> review ──> curate
  │          │          │           │          │
  │          │          │           │          └ Layer 2: LLM proposes facts/decisions/strategies
  │          │          │           │            Layer 3: grounding, merge, trust rules, OKF write
  │          │          │           └ independent checks (process:*, genie/<space>) run on the outcome
  │          │          └ tool loop; every call, result, error and decision goes into the trace (Layer 1)
  │          └ plan that cites the memory IDs it follows
  └ entity + keyword lookup in the bundle, ranked human-reviewed > machine-confirmed > unverified
```

| Concern | Where |
| --- | --- |
| OKF IDs, frontmatter, bundle, index.md | `execution_memory/okf/` |
| Trust rules: no self-verification, edits reset checks, strategies need N episodes | `execution_memory/trust/policy.py` |
| Trace, SQL sandbox, tools, dashboard | `execution_memory/execution/` |
| Independent verifiers (process checks, Genie) | `execution_memory/verification/` |
| Extraction, consolidation, retrieval | `execution_memory/memory/` |
| Agents and the LangGraph flow | `execution_memory/agents/` |

## What is real and what is simulated

- **Real:**
  - every LLM call (planner, engineer, extractor, supervisor), through the configured provider:
    Databricks AI Gateway (`ChatDatabricks`) or OpenRouter (`ChatOpenAI`, for example `openai/gpt-4o-mini`);
  - the agents' choices and recoveries;
  - the OKF files and the trust rules;
  - the Genie check, when a Genie space is set.
- **Simulated, so a run repeats and writes nothing to your workspace:**
  - `analytics-db` is a local SQLite file with PostgreSQL-like limits: a row-by-row INSERT times out
    after `INSERT_TIMEOUT_ROWS`, and `copy` stands in for COPY;
  - dashboard latency comes from a cost model over the rows each refresh scans.
- **The task's runbook says "load with method 'insert'" on purpose.** That outdated guidance is what
  makes the first run fail, and recalled memory overrides it on later runs.

## Run it

Needs Python 3.11 or newer.

```bash
cd execution_memory
python3 -m venv .venv            # or: uv venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env             # then choose an LLM, below
.venv/bin/python -m execution_memory serve                # the UI
.venv/bin/python -m execution_memory demo                 # proof sequence + claims, in the terminal
.venv/bin/python -m execution_memory show                 # list the bundle
.venv/bin/python -m execution_memory show dec.analytics-db.use-copy-load.2026-12-30
.venv/bin/python -m execution_memory review <concept-id> --reviewer a.rao   # human-reviewed
.venv/bin/python -m execution_memory run --scenario catalog-dashboard [--baseline]
.venv/bin/python -m execution_memory reset
.venv/bin/streamlit run output/revenue_dashboard.py      # needs streamlit installed
```

### Choose an LLM (edit two lines in `.env`)

| Option | Set in `.env` |
| --- | --- |
| OpenRouter (no Databricks needed) | `OPENROUTER_API_KEY=<your key>` and `LLM_PROVIDER=openrouter` (the example ships with a Databricks profile filled in, which `auto` would pick) |
| Databricks AI Gateway | `DATABRICKS_CONFIG_PROFILE=<profile>` (from `databricks auth login`) and `CHAT_MODEL=<endpoint>` |

With `LLM_PROVIDER=auto`, Databricks is used when a profile is set; otherwise OpenRouter is used. Set
`LLM_PROVIDER=openrouter` or `databricks` to force one. The memory pipeline is the same with either
provider: extraction, consolidation, trust and the OKF files. Genie needs Databricks. With
OpenRouter only, leave both Genie ids empty and the conversation runs with the data engineer and the
memory analyst.

The bundle is written to `data/okf/northstar-retail/`, with `projects/revenue-analytics/`,
`projects/catalog-sync/` and the shared `agents/data-eng-agent/` scope. Run reports go to `data/runs/`. Traces go to `references/traces/`, and each concept's `sources`
link to the exact `#step-N` it came from.

## Genie

There are two separate Genie roles, with separate settings:

| Variable | Role |
| --- | --- |
| `GENIE_SPACE_ID` | The conversation's Genie agent (the same HR space and `GENIE_MAX_ROWS` as `agentbricks`). It is called through `integrations/genie_space.py`, which uses only `databricks-sdk`. Leave it empty to hide the agent. |
| `GENIE_VERIFIER_SPACE_ID` | An optional independent revenue verifier for the proof runs, set up below. |

### Add Genie as a second verifier (optional)

`python -m scripts.setup_genie_orders` copies the same seeded orders to
`DATA_CATALOG.DATA_SCHEMA.northstar_orders` and creates the Genie space "Execution Memory Revenue
Check". **It writes to your workspace**, so run it yourself, then put the space id it prints in
`GENIE_VERIFIER_SPACE_ID`.

Genie then recomputes store-time revenue on its own. When the numbers match, it verifies the revenue
memories as `genie/<space-id>`.

## Sharing this folder as a zip

Leave out your secrets and local state: `.env` (it holds your keys), `.venv/`, `data/` and `output/`.

```bash
cd .. && zip -r execution_memory.zip execution_memory -x 'execution_memory/.env' \
  'execution_memory/.venv/*' 'execution_memory/data/*' 'execution_memory/output/*' '*/__pycache__/*' '*_cache/*'
```

The receiver creates a venv, copies `.env.example` to `.env`, sets one LLM option, and runs `serve`.

## Tests

```bash
.venv/bin/ruff check . && .venv/bin/python -m pytest -q
```
