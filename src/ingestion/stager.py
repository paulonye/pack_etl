"""
ingestion/stager.py
===================
DataStager — writes normalised DataFrames into DuckDB raw_* staging tables.

Staging tables are the "bronze layer": they mirror the source data exactly
after type normalisation, with no business logic applied. Every downstream
SQL model reads from these tables, not from files.

Each write is idempotent — the target table is dropped and recreated on every
run, so re-running the pipeline always produces a clean, consistent state.
"""

import logging

import pandas as pd

from warehouse.connection import WarehouseConnection

log = logging.getLogger(__name__)


class DataStager:
    """
    Writes source DataFrames into DuckDB staging (raw_*) tables.

    The STAGE_MAP declares the contract between logical source names
    (as returned by RawDataLoader.load_all) and their target table names.
    Adding a new source means adding one line to STAGE_MAP — nothing else.
    """

    STAGE_MAP: dict[str, str] = {
        "users":          "raw_users",
        "booking_events": "raw_booking_events",
        "mentor_tiers":   "raw_mentor_tiers",
    }

    def __init__(self, conn: WarehouseConnection) -> None:
        self.conn = conn

    def _stage_one(self, df: pd.DataFrame, table_name: str) -> None:
        self.conn.create_table_from_df(df, table_name)
        n = self.conn.table_row_count(table_name)
        log.info("  %-28s staged — %d rows", table_name, n)

    def stage_all(self, dataframes: dict[str, pd.DataFrame]) -> None:
        """Stage all sources. Expects keys matching STAGE_MAP."""
        log.info("Staging raw sources into warehouse …")
        for source_key, table_name in self.STAGE_MAP.items():
            self._stage_one(dataframes[source_key], table_name)
