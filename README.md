# Mentorship Marketplace — Local Data Warehouse

A mini data warehouse built with DuckDB + Python that ingests three heterogeneous sources, reconstructs session entities from a raw event stream, validates data quality, and answers the CEO's retention question.

---

## Quick Start

### Option A — Docker (recommended, no local Python setup required)

> **Prerequisites:** Docker installed and running.

```bash
# Build the image and run the full pipeline in one command
make

# Or step by step:
make build      # build the Docker image
make run        # run the full pipeline (ingest → model → validate → analyse)
make validate   # run quality checks only (against an existing warehouse)
make clean      # remove the generated warehouse.duckdb to force a fresh run
make rebuild    # clean + build (use after code changes)
```

The generated `warehouse.duckdb` is written to your local `data/` folder via a volume mount, so it persists after the container exits.

### Option B — Local Python

> **Prerequisites:** Python 3.11+

```bash
# Install dependencies
pip install -r requirements.txt

# Run the full pipeline (ingest → model → validate → analyse)
python src/main.py

# Run quality checks only (against an existing warehouse, no re-ingestion)
python src/main.py --validate-only
```

> Run all commands from the **project root** (the folder containing `src/`, `models/`, `data/`).

---

## Project Structure

```
.
├── data/
│   ├── raw/
│   │   ├── users_db_export.csv       # Postgres snapshot
│   │   ├── booking_events.json       # Third-party event stream
│   │   └── mentor_tiers.csv          # Ops Google Sheet export
│   └── warehouse.duckdb              # Generated: local DuckDB warehouse
├── models/                           # dbt-style SQL model files
│   ├── staging/                      # Layer 1: raw_* → cleaned, typed stg_* tables
│   │   ├── stg_users.sql
│   │   ├── stg_booking_events.sql
│   │   └── stg_mentor_tiers.sql
│   ├── dim_users.sql                 # Layer 2: stg_* → business-ready dimensions
│   ├── dim_mentors.sql
│   ├── fct_sessions.sql              # Layer 3: stg_* → session fact table
│   └── analysis_rebooking_rate.sql   # Layer 4: dim_* + fct_* → CEO analysis
├── src/
│   ├── main.py                       # Pipeline class + CLI entrypoint
│   ├── config.py                     # All paths and constants (single source of truth)
│   ├── warehouse/
│   │   └── connection.py             # WarehouseConnection (DuckDB context manager)
│   ├── ingestion/
│   │   ├── loader.py                 # RawDataLoader  — reads & type-normalises sources
│   │   └── stager.py                 # DataStager     — writes DataFrames to raw_* tables
│   ├── modelling/
│   │   └── builder.py                # ModelBuilder   — executes SQL models in order
│   ├── validation/
│   │   └── checker.py                # QualityChecker + CheckResult dataclass
│   └── analysis/
│       └── reporter.py               # AnalysisReporter — runs CEO query, formats output
├── Dockerfile
├── Makefile
├── requirements.txt
└── README.md
```

---

## The Answer — CEO Rebooking Rate Analysis

**Question:** "Are our Top Tier mentors actually delivering better retention than standard ones?"

**Result (30-day rebooking window):**

| Mentor Tier   | Users with ≥1 Session | Rebooked within 30 Days | Rebooking Rate |
|---------------|----------------------:|------------------------:|---------------:|
| Gold          | 42                    | 26                      | **61.90%**     |
| Silver/Bronze | 90                    | 22                      | **24.44%**     |

**Short answer: Yes, decisively.**

Gold-tier mentors drive a **2.5× higher rebooking rate** (61.9% vs 24.4%). Users who started with a Gold mentor are significantly more likely to return for a second session within the month.

**Caveats before acting on this:**
- Correlation vs causation: Gold mentors may be matched with higher-intent users to begin with (selection bias). We'd need randomised assignment or a propensity-score model to confirm causality.
- Sample size: Gold tier has 42 users vs 90 for Silver/Bronze. The signal is strong but a larger population would increase confidence.
- Churn status: The analysis includes all user statuses. Filtering to `active` users only may sharpen the picture.

---

## Pipeline Run Stats

```
raw_users:              155 rows ingested (including 5 duplicates)
dim_users:              150 rows (after deduplication)
raw_booking_events:     842 events
fct_sessions:           203 valid sessions (13 with imputed 30-min duration)
dim_mentors:            15 rows

Quality checks:
  ✓ PASS  No sessions with negative duration
  ✓ PASS  Orphan booking rate 0.00% ≤ 5% threshold (0/203)
  ✓ PASS  All mentor_ids in fct_sessions match dim_mentors
```

---

## Architectural Decision Record (ADR)

### ADR-001: DuckDB over SQLite

**Decision:** Use DuckDB as the local warehouse engine.

**Reasoning:** This workload is analytical — aggregations over hundreds of rows, window functions for session reconstruction, and interval arithmetic for the 30-day rebooking window. DuckDB is a columnar, vectorised engine purpose-built for this pattern. SQLite is a row-store designed for transactional workloads; every time-series query and window function would work against its grain. DuckDB also natively reads CSV and JSON, has a first-class Python API, and its SQL dialect is close to what we'd write in Snowflake — making the eventual migration cheaper.

### ADR-002: Star Schema (not normalised)

**Decision:** One fact table (`fct_sessions`) and two dimension tables (`dim_users`, `dim_mentors`). No bridge or junction tables at this stage.

**Reasoning:** The primary consumer of this data is analytical queries, not transactional reads. A star schema means the CEO's rebooking query is a single-level join — readable, fast, and self-documenting. A fully normalised (3NF) model would require multi-hop joins for every business question and adds complexity without analytical benefit at this scale. If we later add a `dim_companies` or `dim_products` layer, the star schema extends cleanly.

### ADR-003: Event Stream → Fact Table via Running SUM

**Decision:** Reconstruct sessions from the event stream using a running `SUM` of `booking_requested` events as a session group counter, partitioned by `(user_id, mentor_id)` ordered by timestamp.

**Reasoning:** The event log is append-only. Each `booking_requested` marks the start of a booking cycle. By computing a running cumulative count of these events, every subsequent event in the same cycle (confirmed, started, ended, cancelled) inherits the same group integer. This handles the cancel-and-retry pattern correctly without complex LAG/LEAD logic: the cancelled cycle becomes group N (no `session_started` → excluded by validity gate), and the successful retry becomes group N+1. The approach is deterministic, handles missing `session_ended` events gracefully, and is understandable to anyone who reads the SQL.

### ADR-004: Deterministic Composite Session Key

**Decision:** `session_id = {user_id}_{mentor_id}_{session_group}` (e.g., `1105_M-1_1`).

**Reasoning:** A UUID generated at load time is unique but not idempotent — re-running the pipeline produces different keys, which breaks incremental loads and downstream joins in any BI tool that caches by key. A composite key derived from the natural group identifier is deterministic across runs, human-readable for debugging, and carries semantic meaning (you can immediately see which user, which mentor, which booking cycle).

### ADR-005: Type normalisation at staging, not in models

**Decision:** Mixed `int`/`string` user_ids are normalised to `INTEGER` in the Python staging layer, before any SQL runs.

**Reasoning:** Pushing type coercion into SQL models creates coupling — every downstream model needs to remember to cast. Normalising once at the boundary (Python ingestion) means all SQL models can assume clean types. This mirrors the "bronze → silver" contract in a medallion architecture: raw data lands as-is, staging is the first cleaning layer.

---

## Current Architecture — What Is Actually Implemented

```
 Raw Sources             Python (src/)              DuckDB (warehouse.duckdb)
 ───────────────         ──────────────────         ──────────────────────────────────────────
                         ┌────────────────┐
 users_db_export.csv ──┐ │ RawDataLoader  │         ┌──────────────────────┐
                        ├▶│ + DataStager   │─stage──▶│ raw_users            │  ← bronze
 booking_events.json ──┤ │                │         │ raw_booking_events   │
                        │ │ Python does    │         │ raw_mentor_tiers     │
 mentor_tiers.csv    ──┘ │ only what SQL  │         └──────────┬───────────┘
                         │ cannot:        │                    │
                         │ · JSON parsing │         ┌──────────▼───────────┐
                         │ · int/str id   │         │ stg_users            │  ← silver
                         │   unification  │─build──▶│ stg_booking_events   │
                         │ · rowid stamp  │         │ stg_mentor_tiers     │
                         └────────────────┘         │                      │
                                                    │ SQL handles:         │
                                                    │ · type casting       │
                                                    │ · deduplication      │
                                                    │ · whitespace trim    │
                                                    │ · tier normalisation │
                                                    └──────────┬───────────┘
                         ┌────────────────┐                    │
                         │ ModelBuilder   │         ┌──────────▼───────────┐
                         │                │─build──▶│ dim_users            │  ← gold
                         │ Executes SQL   │         │ dim_mentors          │
                         │ models in      │         │ fct_sessions         │
                         │ layer order    │         └──────────┬───────────┘
                         └────────────────┘                    │
                                                               │
                         ┌────────────────┐                    │
                         │ QualityChecker │◀───────────────────┘
                         │                │  ✗ FAIL → pipeline halts (exit 1)
                         │ · No neg. dur. │  ✓ PASS → continue
                         │ · Orphan ≤ 5%  │
                         │ · No unk. ment.│
                         └───────┬────────┘
                                 │ all passed
                                 ▼
                         ┌────────────────┐
                         │ AnalysisReport │
                         │                │──▶ Console output
                         │ CEO rebooking  │
                         │ rate (30-day)  │
                         └────────────────┘
```

The pipeline has four layers in DuckDB: **bronze** (`raw_*`) lands data as-is from source files; **silver** (`stg_*`) applies all cleaning in SQL; **gold** (`dim_*`, `fct_*`) contains business-ready models. All layers are orchestrated by the `Pipeline` class in `main.py`.

---

## Scale Strategy — If Building This for Real on AWS + Snowflake Next Week

The local DuckDB setup is a faithful simulation. Here is what each component maps to in a production architecture and why.

**Replace DuckDB with Snowflake (or Redshift)**
Snowflake's separation of storage and compute means the same SQL models run at any scale with no refactoring. The DuckDB SQL dialect we wrote is deliberately close to ANSI SQL + Snowflake's extensions (window functions, interval arithmetic, COALESCE patterns) — the migration is mostly a connection string change, not a rewrite.

**Replace manual CSV/JSON files with Fivetran or Airbyte**
The three sources — Postgres, a third-party booking tool, and Google Sheets — are all supported Fivetran connectors. This eliminates the brittle export-and-copy step, gives us CDC (change data capture) on the Postgres source so we get updates rather than full snapshots, and means new rows land in S3 (raw layer) within minutes. The retry-logic duplicate bug in users would be caught automatically by Fivetran's deduplication on the primary key.

**Add an S3 Raw Layer (Bronze)**
Before data touches the warehouse, raw JSON and CSV should land in S3 with a date-partitioned prefix (`s3://bucket/raw/booking_events/2023/07/01/`). This is the immutable audit trail. If a transformation bug corrupts the warehouse, we can replay from S3 without re-pulling from the source systems. DuckDB already reads S3 directly — this is a one-line change in the staging functions.

**Replace the SQL files with dbt**
The `/models` directory is already structured like a dbt project. Migrating is: add `dbt_project.yml`, convert `CREATE OR REPLACE TABLE … AS` to `{{ config(materialized='table') }} SELECT …`. Immediate gains: lineage graph in the dbt docs site, column-level tests replacing our hand-written quality checks, CI/CD integration via dbt Cloud so every PR runs the models on a clone of prod data before merge.

**Replace the Python quality checks with Great Expectations or dbt Tests**
Our three manual checks are a start. Great Expectations provides a catalogue of expectations (not-null, unique, accepted-values, table-row-count-between) with HTML reports and Slack alerting built in. dbt Tests cover the same ground with less boilerplate for warehouse-native checks.

**Add Airflow or Prefect for orchestration**
The `ingest.py` script is a single-node, sequential pipeline. As sources grow, we want parallel ingestion, dependency graphs (run fct_sessions only after both dim_users and dim_mentors succeed), and retries with backoff. Airflow on MWAA (managed AWS) or Prefect Cloud handles this. Each function in `ingest.py` maps to a DAG task.

**Add Monte Carlo for Data Observability**
None of the above catches silent quality regressions — a table that builds without error but returns wrong results because the upstream booking API changed a field name. Monte Carlo (or Bigeye) runs statistical anomaly detection on every table in the warehouse after each pipeline run and pages the on-call engineer before a VP sees a broken dashboard.

**Summary Architecture:**

```
Postgres (CDC) ──┐
Booking API ─────┼──▶ Fivetran ──▶ S3 (Bronze) ──▶ Snowflake Staging ──▶ dbt ──▶ Snowflake Warehouse
Google Sheets ───┘                                                          │
                                                                            └──▶ Great Expectations
                                                                                 ──▶ Tableau / Looker
                                                                 Airflow orchestrates the full DAG
                                                                 Monte Carlo monitors every table
```
