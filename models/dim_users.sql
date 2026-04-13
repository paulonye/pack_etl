-- =============================================================================
-- dim_users.sql
-- Cleaned, business-ready user dimension.
--
-- All type casting and deduplication has already been handled in
-- staging/stg_users.sql. This model's sole responsibility is to present
-- the canonical user grain for downstream joins and analysis.
--
-- Reads from : stg_users
-- =============================================================================

CREATE OR REPLACE TABLE dim_users AS
SELECT
    user_id,
    company_id,
    signup_date,
    status,
    is_active
FROM stg_users;
