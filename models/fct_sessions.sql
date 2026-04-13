-- =============================================================================
-- fct_sessions.sql
-- Reconstructs the "Session" entity from the cleaned booking event stream.
--
-- All type casting and column normalisation has been handled upstream in
-- staging/stg_booking_events.sql. This model focuses entirely on the
-- session reconstruction logic.
--
-- Core design — running SUM as session group counter:
--   Each booking_requested event increments a counter within the
--   (user_id, mentor_id) partition ordered by event_ts. This assigns a
--   stable integer group ID to every event in the same booking cycle,
--   correctly handling cancel-and-retry flows: the cancelled cycle becomes
--   group N (no session_started → excluded by validity gate), and the
--   successful retry becomes group N+1.
--
-- Validity rule  : session_started event must be present.
-- Duration rule  : session_ended - session_started; default 30 mins if missing.
-- Session key    : deterministic composite {user_id}_{mentor_id}_{session_group}
--
-- Reads from : stg_booking_events
-- =============================================================================

CREATE OR REPLACE TABLE fct_sessions AS
WITH numbered_events AS (
    SELECT
        user_id,
        mentor_id,
        event_type,
        event_ts,
        SUM(CASE WHEN event_type = 'booking_requested' THEN 1 ELSE 0 END)
            OVER (
                PARTITION BY user_id, mentor_id
                ORDER BY event_ts
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            )                           AS session_group
    FROM stg_booking_events
),

session_groups AS (
    SELECT
        user_id,
        mentor_id,
        session_group,
        MAX(CASE WHEN event_type = 'booking_confirmed'
                 THEN 1 ELSE 0 END)     AS was_confirmed,
        MAX(CASE WHEN event_type = 'booking_cancelled'
                 THEN 1 ELSE 0 END)     AS was_cancelled,
        MAX(CASE WHEN event_type = 'session_started'
                 THEN event_ts END)     AS session_started_at,
        MAX(CASE WHEN event_type = 'session_ended'
                 THEN event_ts END)     AS session_ended_at
    FROM numbered_events
    GROUP BY user_id, mentor_id, session_group
)

SELECT
    -- Deterministic composite key
    CAST(user_id AS VARCHAR)
        || '_' || mentor_id
        || '_' || CAST(session_group AS VARCHAR)            AS session_id,

    user_id,
    mentor_id,
    session_group,
    session_started_at,

    COALESCE(
        session_ended_at,
        session_started_at + INTERVAL '30' MINUTE
    )                                                       AS session_ended_at,

    session_ended_at IS NULL                                AS is_duration_imputed,

    DATEDIFF(
        'second',
        session_started_at,
        COALESCE(session_ended_at, session_started_at + INTERVAL '30' MINUTE)
    )                                                       AS duration_seconds,

    was_confirmed,
    was_cancelled

FROM session_groups
WHERE session_started_at IS NOT NULL;   -- validity gate: must have started
