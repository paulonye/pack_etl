"""
warehouse/connection.py
=======================
WarehouseConnection — a lightweight context-manager wrapper around DuckDB.

Why wrap DuckDB at all?
  - Gives the rest of the codebase a stable interface: if we ever swap DuckDB
    for a remote Snowflake connector, only this file changes.
  - Centralises connection lifecycle (open, close, error handling).
  - Provides convenience methods (scalar, query, create_table_from_df) that
    keep calling code concise and free of boilerplate.

Usage:
    with WarehouseConnection(Paths.DB) as conn:
        conn.execute("SELECT 1")
        df = conn.query("SELECT * FROM dim_users")
        n  = conn.scalar("SELECT COUNT(*) FROM fct_sessions")
"""

import logging
from pathlib import Path

import duckdb
import pandas as pd

log = logging.getLogger(__name__)


class WarehouseConnection:
    """
    Context-managed DuckDB connection.

    Opens on __enter__, closes on __exit__ — use it with a `with` statement.
    All raw DuckDB calls are funnelled through the three public methods
    (execute, query, scalar) plus the DataFrame helper.
    """

    def __init__(self, db_path: Path, read_only: bool = False) -> None:
        self.db_path   = db_path
        self.read_only = read_only
        self._conn: duckdb.DuckDBPyConnection | None = None

    # ------------------------------------------------------------------
    # Context manager protocol
    # ------------------------------------------------------------------

    def __enter__(self) -> "WarehouseConnection":
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = duckdb.connect(str(self.db_path), read_only=self.read_only)
        log.info("Warehouse connection opened → %s", self.db_path)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if self._conn:
            self._conn.close()
            log.debug("Warehouse connection closed.")
        return False  # never suppress exceptions

    # ------------------------------------------------------------------
    # Query interface
    # ------------------------------------------------------------------

    def execute(self, sql: str) -> None:
        """Run a DDL or DML statement (no return value expected)."""
        self._conn.execute(sql)

    def query(self, sql: str) -> pd.DataFrame:
        """Run a SELECT and return results as a pandas DataFrame."""
        return self._conn.execute(sql).df()

    def scalar(self, sql: str) -> int | float | str:
        """Run a single-value SELECT and return the raw Python value."""
        return self._conn.execute(sql).fetchone()[0]

    # ------------------------------------------------------------------
    # DataFrame helper
    # ------------------------------------------------------------------

    def create_table_from_df(self, df: pd.DataFrame, table_name: str) -> None:
        """
        Write a DataFrame into a DuckDB table, replacing it if it exists.

        The DataFrame is registered as a named view so DuckDB can reference
        it in SQL without relying on frame-inspection magic.
        """
        self._conn.execute(f"DROP TABLE IF EXISTS {table_name}")
        self._conn.register("_staging_buffer", df)
        self._conn.execute(f"CREATE TABLE {table_name} AS SELECT * FROM _staging_buffer")
        self._conn.execute("DROP VIEW IF EXISTS _staging_buffer")

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def table_row_count(self, table_name: str) -> int:
        return self.scalar(f"SELECT COUNT(*) FROM {table_name}")
