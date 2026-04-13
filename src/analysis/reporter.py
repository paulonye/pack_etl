"""
analysis/reporter.py
====================
AnalysisReporter — executes the CEO rebooking-rate query and formats output.

Separation of concerns:
  - The SQL query lives in models/analysis_rebooking_rate.sql (the logic).
  - This class owns execution and presentation (the delivery).
  - If the CEO asks a second question tomorrow, add a new method here and
    a new SQL file in /models/ — nothing else changes.
"""

import logging

import pandas as pd

from config import Paths
from warehouse.connection import WarehouseConnection

log = logging.getLogger(__name__)

_REPORT_WIDTH = 64


class AnalysisReporter:
    """Runs business analysis queries and formats their output for humans."""

    def __init__(self, conn: WarehouseConnection) -> None:
        self.conn = conn

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def rebooking_rate_by_tier(self) -> pd.DataFrame:
        """
        Compare the 30-day rebooking rate of users whose first mentor was
        Gold tier vs Silver/Bronze tier.

        Returns a DataFrame with columns:
          mentor_tier_group, total_users_with_session,
          users_rebooked_within_30d, rebooking_rate_pct
        """
        log.info("Executing rebooking-rate analysis …")
        sql = (Paths.MODELS_DIR / "analysis_rebooking_rate.sql").read_text()
        return self.conn.query(sql)

    # ------------------------------------------------------------------
    # Presentation
    # ------------------------------------------------------------------

    @staticmethod
    def print_rebooking_report(df: pd.DataFrame) -> None:
        """Print the rebooking-rate results as a formatted console table."""
        print()
        print("=" * _REPORT_WIDTH)
        print("CEO ANALYSIS — Rebooking Rate by Mentor Tier (30-day window)")
        print("=" * _REPORT_WIDTH)
        print(df.to_string(index=False))
        print("=" * _REPORT_WIDTH)
        print()
