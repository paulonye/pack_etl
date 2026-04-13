"""
ingestion/loader.py
===================
RawDataLoader — reads source files and lands them in DuckDB as-is.

Responsibility boundary (strict):
  This class does ONLY what Python must do — operations that cannot be
  expressed in SQL because they are pre-schema, pre-DataFrame concerns:

    1. JSON parsing (no SQL equivalent for reading from disk).
    2. Mixed int/string user_id unification — the JSON source emits some
       user_ids as Python ints and others as Python strings. This type
       inconsistency must be resolved before a DataFrame can be constructed
       and before DuckDB can infer a stable column type.
    3. _ingestion_rowid — a synthetic row-order stamp added at load time
       so that the staging model can deterministically pick the first-seen
       row when deduplicating.

  Everything else — type casting, whitespace trimming, deduplication logic,
  tier normalisation — is handled in the staging SQL models, where it is
  visible in the model lineage and testable alongside the models that
  depend on it.
"""

import json
import logging

import pandas as pd

from config import Paths

log = logging.getLogger(__name__)


class RawDataLoader:
    """Reads raw source files and returns minimally-prepared DataFrames."""

    def load_users(self) -> pd.DataFrame:
        """
        Load users_db_export.csv.

        Python responsibilities:
          - Cast user_id and company_id to Int64 so DuckDB creates the
            staging table with a consistent INTEGER column type.
          - Stamp _ingestion_rowid to preserve CSV row order for
            deterministic deduplication in stg_users.sql.
        """
        df = pd.read_csv(Paths.USERS_FILE, dtype=str)
        df["user_id"]          = pd.to_numeric(df["user_id"],    errors="coerce").astype("Int64")
        df["company_id"]       = pd.to_numeric(df["company_id"], errors="coerce").astype("Int64")
        df["_ingestion_rowid"] = range(len(df))
        log.info("Loaded users: %d rows (raw, including duplicates)", len(df))
        return df

    def load_booking_events(self) -> pd.DataFrame:
        """
        Load booking_events.json.

        Python responsibilities:
          - Parse JSON from disk.
          - Unify mixed int/string user_id to a single type before the
            DataFrame is constructed. DuckDB cannot resolve this at
            schema-inference time if the column contains both types.

        Everything else (timestamp casting, whitespace trimming, event_type
        normalisation) is handled in stg_booking_events.sql.
        """
        with open(Paths.BOOKING_EVENTS_FILE) as fh:
            events = json.load(fh)

        for event in events:
            event["user_id"] = str(event["user_id"])   # unify before DataFrame

        df = pd.DataFrame(events)
        df["user_id"] = pd.to_numeric(df["user_id"], errors="coerce").astype("Int64")
        log.info("Loaded booking events: %d rows", len(df))
        return df

    def load_mentor_tiers(self) -> pd.DataFrame:
        """
        Load mentor_tiers.csv.

        Python does nothing beyond reading the file — all cleaning
        (whitespace trimming, tier normalisation, type casting) is handled
        in stg_mentor_tiers.sql.
        """
        df = pd.read_csv(Paths.MENTOR_TIERS_FILE, dtype=str)
        log.info("Loaded mentor tiers: %d rows", len(df))
        return df

    def load_all(self) -> dict[str, pd.DataFrame]:
        """Load all three sources and return them keyed by logical name."""
        return {
            "users":          self.load_users(),
            "booking_events": self.load_booking_events(),
            "mentor_tiers":   self.load_mentor_tiers(),
        }
