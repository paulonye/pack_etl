-- =============================================================================
-- staging/stg_users.sql
-- First cleaning layer for the Postgres users snapshot.
--
-- Responsibilities (all SQL-expressible, so they belong here not in Python):
--   1. Deduplicate rows produced by the app's retry-logic bug.
--      Strategy: ROW_NUMBER over user_id ordered by _ingestion_rowid (load
--      order) keeps strictly the first-seen occurrence — deterministic across
--      pipeline re-runs.
--   2. Cast signup_date to a proper DATE type.
--   3. Derive is_active as a boolean for convenience in downstream models.
--
-- Reads from : raw_users  (Python-staged, types already normalised to INTEGER)
-- Read by    : dim_users
-- =============================================================================

CREATE OR REPLACE TABLE stg_users AS
WITH deduped AS (
    SELECT
        user_id,
        company_id,
        signup_date,
        status,
        ROW_NUMBER() OVER (
            PARTITION BY user_id
            ORDER BY _ingestion_rowid
        ) AS rn
    FROM raw_users
)
SELECT
    user_id,
    company_id,
    CAST(signup_date AS DATE)                               AS signup_date,
    status,
    CASE WHEN status = 'active' THEN TRUE ELSE FALSE END    AS is_active
FROM deduped
WHERE rn = 1;
