-- =============================================================================
-- staging/stg_mentor_tiers.sql
-- First cleaning layer for the Ops team Google Sheet export.
--
-- Responsibilities:
--   1. Trim leading/trailing whitespace from mentor_id and tier — a common
--      artefact of copy-paste exports from Google Sheets.
--   2. Normalise tier to consistent title-case (Gold / Silver / Bronze)
--      regardless of how the Ops team typed it.
--   3. Cast hourly_rate to INTEGER (arrives as a string in CSV exports).
--
-- Reads from : raw_mentor_tiers
-- Read by    : dim_mentors
-- =============================================================================

CREATE OR REPLACE TABLE stg_mentor_tiers AS
SELECT
    TRIM(mentor_id)                         AS mentor_id,
    CASE UPPER(TRIM(tier))
        WHEN 'GOLD'   THEN 'Gold'
        WHEN 'SILVER' THEN 'Silver'
        WHEN 'BRONZE' THEN 'Bronze'
        ELSE TRIM(tier)
    END                                     AS tier,
    CAST(hourly_rate AS INTEGER)            AS hourly_rate
FROM raw_mentor_tiers;
