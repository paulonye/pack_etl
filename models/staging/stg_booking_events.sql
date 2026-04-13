-- =============================================================================
-- staging/stg_booking_events.sql
-- First cleaning layer for the third-party booking event stream.
--
-- Responsibilities:
--   1. Cast the timestamp string to a proper TIMESTAMP type. All time
--      arithmetic in fct_sessions depends on this cast being done once,
--      here, rather than scattered across multiple downstream models.
--   2. Rename `timestamp` → `event_ts` to avoid colliding with the SQL
--      reserved word TIMESTAMP and to signal the column carries event time.
--   3. Trim whitespace from mentor_id (defensive — mirrors stg_mentor_tiers).
--   4. Normalise event_type to lowercase so pattern-matching in fct_sessions
--      is case-insensitive by construction.
--
-- Note on user_id:
--   The mixed int/string type problem in the JSON source is a Python-layer
--   concern — it must be resolved before DuckDB can infer a schema for the
--   column. RawDataLoader handles this. By the time data lands in
--   raw_booking_events, user_id is already INTEGER. No cast is needed here.
--
-- Reads from : raw_booking_events
-- Read by    : fct_sessions
-- =============================================================================

CREATE OR REPLACE TABLE stg_booking_events AS
SELECT
    event_id,
    user_id,
    TRIM(mentor_id)                         AS mentor_id,
    CAST(timestamp AS TIMESTAMP)            AS event_ts,
    LOWER(TRIM(event_type))                 AS event_type
FROM raw_booking_events;
