"""
modelling/builder.py
====================
ModelBuilder — executes all SQL models in strict dependency order.

Layer ordering (must be respected):
  1. Staging  (stg_*)  — raw_* tables → cleaned, typed staging tables
  2. Dimensions (dim_*) — stg_* → business-ready dimension tables
  3. Facts      (fct_*) — stg_* + dim_* → fact tables
  4. Analysis           — dim_* + fct_* → business insight queries

Each public method corresponds to one SQL file. _run_model handles
file loading, execution, and row count logging uniformly.
"""

import logging

from config import Paths
from warehouse.connection import WarehouseConnection

log = logging.getLogger(__name__)


class ModelBuilder:
    """
    Reads SQL files from /models/ and executes them against the warehouse.

    To add a new model:
      1. Create the SQL file in /models/ (or /models/staging/).
      2. Add a method here that calls _run_model.
      3. Call it from build_all at the correct position in the dependency chain.
    """

    def __init__(self, conn: WarehouseConnection) -> None:
        self.conn = conn

    def _run_model(self, relative_path: str, table_name: str) -> int:
        """Execute a SQL model file and return the resulting row count."""
        sql = (Paths.MODELS_DIR / relative_path).read_text()
        self.conn.execute(sql)
        return self.conn.table_row_count(table_name)

    # ------------------------------------------------------------------
    # Layer 1 — Staging models
    # Must run before any dimension or fact model.
    # ------------------------------------------------------------------

    def build_stg_users(self) -> None:
        n = self._run_model("staging/stg_users.sql", "stg_users")
        log.info("stg_users built           — %d rows (duplicates removed)", n)

    def build_stg_booking_events(self) -> None:
        n = self._run_model("staging/stg_booking_events.sql", "stg_booking_events")
        log.info("stg_booking_events built  — %d rows", n)

    def build_stg_mentor_tiers(self) -> None:
        n = self._run_model("staging/stg_mentor_tiers.sql", "stg_mentor_tiers")
        log.info("stg_mentor_tiers built    — %d rows", n)

    # ------------------------------------------------------------------
    # Layer 2 — Dimension models
    # Depend on staging tables; must run before fct_sessions.
    # ------------------------------------------------------------------

    def build_dim_users(self) -> None:
        n = self._run_model("dim_users.sql", "dim_users")
        log.info("dim_users built           — %d rows", n)

    def build_dim_mentors(self) -> None:
        n = self._run_model("dim_mentors.sql", "dim_mentors")
        log.info("dim_mentors built         — %d rows", n)

    # ------------------------------------------------------------------
    # Layer 3 — Fact models
    # Depend on staging tables; quality checks join against dim tables.
    # ------------------------------------------------------------------

    def build_fct_sessions(self) -> None:
        n = self._run_model("fct_sessions.sql", "fct_sessions")
        imputed = self.conn.scalar(
            "SELECT COUNT(*) FROM fct_sessions WHERE is_duration_imputed"
        )
        log.info(
            "fct_sessions built        — %d valid sessions (%d with imputed 30-min duration)",
            n, imputed,
        )

    # ------------------------------------------------------------------
    # Orchestration
    # ------------------------------------------------------------------

    def build_all(self) -> None:
        """Build all layers in dependency order: staging → dims → facts."""
        log.info("Building staging layer …")
        self.build_stg_users()
        self.build_stg_booking_events()
        self.build_stg_mentor_tiers()

        log.info("Building dimensional model …")
        self.build_dim_users()
        self.build_dim_mentors()
        self.build_fct_sessions()
