-- =============================================================================
-- dim_mentors.sql
-- Cleaned mentor dimension with tier classification and grouping.
--
-- All whitespace trimming, type casting, and tier normalisation has been
-- handled in staging/stg_mentor_tiers.sql. This model adds the analytical
-- columns (tier_rank, tier_group) that are business logic, not cleaning.
--
-- tier_rank  : numeric sort order for tiers (Gold=1, Silver=2, Bronze=3)
-- tier_group : binary grouping used by the CEO rebooking-rate analysis
--              ('Gold' vs 'Silver/Bronze')
--
-- Reads from : stg_mentor_tiers
-- =============================================================================

CREATE OR REPLACE TABLE dim_mentors AS
SELECT
    mentor_id,
    tier,
    hourly_rate,
    CASE tier
        WHEN 'Gold'   THEN 1
        WHEN 'Silver' THEN 2
        WHEN 'Bronze' THEN 3
        ELSE 99
    END                                     AS tier_rank,
    CASE tier
        WHEN 'Gold' THEN 'Gold'
        ELSE 'Silver/Bronze'
    END                                     AS tier_group
FROM stg_mentor_tiers;
