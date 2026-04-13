-- =============================================================================
-- analysis_rebooking_rate.sql
-- Answers the CEO question:
--   "Are our Top Tier mentors delivering better retention than standard ones?"
--
-- Metric: Rebooking Rate
--   Definition: % of users who completed a second session within 30 days
--               of their first session.
--
-- Methodology:
--   1. Rank every user's sessions chronologically.
--   2. Identify each user's FIRST session and the tier of that mentor
--      (this is the "treatment" — Gold vs Silver/Bronze).
--   3. Check whether the same user has any subsequent session with a
--      session_started_at within 30 days of their first session.
--   4. Aggregate by tier group to produce rebooking rate %.
--
-- Note on attribution:
--   We attribute the tier based on the FIRST mentor the user worked with.
--   This is the cleanest causal lens — we're asking whether the initial
--   mentor experience drove re-engagement, not the most recent one.
-- =============================================================================

WITH ranked_sessions AS (
    SELECT
        fs.session_id,
        fs.user_id,
        fs.mentor_id,
        fs.session_started_at,
        dm.tier,
        dm.tier_group,
        ROW_NUMBER() OVER (
            PARTITION BY fs.user_id
            ORDER BY fs.session_started_at
        ) AS session_rank
    FROM fct_sessions fs
    JOIN dim_mentors dm
        ON fs.mentor_id = dm.mentor_id
),

first_sessions AS (
    -- Each user's first-ever session and the tier they were assigned.
    SELECT
        user_id,
        mentor_id                       AS first_mentor_id,
        tier                            AS first_mentor_tier,
        tier_group                      AS first_mentor_tier_group,
        session_started_at              AS first_session_at
    FROM ranked_sessions
    WHERE session_rank = 1
),

rebooked_users AS (
    -- Users who returned for at least one more session within 30 days.
    SELECT DISTINCT rs.user_id
    FROM ranked_sessions rs
    JOIN first_sessions    fs ON rs.user_id = fs.user_id
    WHERE rs.session_rank > 1
      AND rs.session_started_at <= fs.first_session_at + INTERVAL '30' DAY
)

SELECT
    fs.first_mentor_tier_group                              AS mentor_tier_group,
    COUNT(DISTINCT fs.user_id)                              AS total_users_with_session,
    COUNT(DISTINCT rb.user_id)                              AS users_rebooked_within_30d,
    ROUND(
        100.0 * COUNT(DISTINCT rb.user_id)
              / NULLIF(COUNT(DISTINCT fs.user_id), 0),
        2
    )                                                       AS rebooking_rate_pct
FROM first_sessions fs
LEFT JOIN rebooked_users rb
    ON fs.user_id = rb.user_id
GROUP BY fs.first_mentor_tier_group
ORDER BY rebooking_rate_pct DESC;
