"""
config.py
=========
Single source of truth for all paths and pipeline constants.

Changing a file location, a DB path, or a quality threshold means
editing exactly one place — here.
"""

from pathlib import Path

# Project root is one level above /src
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Paths:
    """Filesystem locations used across the pipeline."""

    # Raw source files
    RAW_DIR              = PROJECT_ROOT / "data" / "raw"
    USERS_FILE           = RAW_DIR / "users_db_export.csv"
    BOOKING_EVENTS_FILE  = RAW_DIR / "booking_events.json"
    MENTOR_TIERS_FILE    = RAW_DIR / "mentor_tiers.csv"

    # Warehouse
    DB = PROJECT_ROOT / "data" / "warehouse.duckdb"

    # SQL model files (dbt-style, executed by ModelBuilder)
    MODELS_DIR = PROJECT_ROOT / "models"


class QualityThresholds:
    """
    Numeric thresholds for the data quality gate checks.
    Adjust these to tighten or relax the pipeline's acceptance criteria.
    """

    # % of sessions allowed to reference an unknown user before the
    # pipeline fails. Some lag between sources is tolerable; >5% is systemic.
    ORPHAN_BOOKING_RATE_PCT: float = 5.0
