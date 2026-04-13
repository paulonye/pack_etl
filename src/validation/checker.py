"""
validation/checker.py
=====================
QualityChecker — runs data quality gates after the model build.

Design:
  Each check is an isolated method that returns a CheckResult dataclass.
  This makes individual checks testable, the list of checks extensible
  (add a method + register it in CHECKS), and the results composable
  (run_all returns a list you can inspect, log, or send to an alerting system).

The three gates (in order of severity logic):
  1. No negative session durations       — zero-tolerance, signals timestamp corruption.
  2. Orphan booking rate ≤ 5%            — threshold-based, tolerates minor source lag.
  3. No unknown mentor IDs               — zero-tolerance, we own the complete roster.
"""

import logging
from dataclasses import dataclass
from typing import Callable

from config import QualityThresholds
from warehouse.connection import WarehouseConnection

log = logging.getLogger(__name__)


@dataclass
class CheckResult:
    """Immutable result of a single quality check."""
    name:    str
    passed:  bool
    message: str


class QualityChecker:
    """
    Runs all registered quality checks and aggregates the results.

    Adding a new check:
      1. Write a method that returns a CheckResult.
      2. Add it to the CHECKS list at the bottom of __init__.
      run_all() will pick it up automatically.
    """

    def __init__(self, conn: WarehouseConnection) -> None:
        self.conn = conn
        self._checks: list[Callable[[], CheckResult]] = [
            self.check_no_negative_duration,
            self.check_orphan_booking_rate,
            self.check_no_unknown_mentors,
        ]

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    def check_no_negative_duration(self) -> CheckResult:
        """
        FAIL if any session has duration_seconds < 0.
        A negative value means session_ended was recorded before session_started —
        a timestamp ordering bug in the upstream booking tool.
        """
        bad = self.conn.scalar(
            "SELECT COUNT(*) FROM fct_sessions WHERE duration_seconds < 0"
        )
        if bad > 0:
            return CheckResult(
                name    = "No Negative Duration",
                passed  = False,
                message = f"{bad} session(s) have negative duration_seconds — "
                          f"check upstream timestamp ordering.",
            )
        return CheckResult(
            name    = "No Negative Duration",
            passed  = True,
            message = "All session durations are non-negative.",
        )

    def check_orphan_booking_rate(self) -> CheckResult:
        """
        FAIL if more than ORPHAN_BOOKING_RATE_PCT% of sessions reference a
        user_id absent from dim_users.

        A small rate is tolerable (CDC lag, timing windows between sources).
        A large rate signals a structural problem: a broken join key, a missed
        migration, or a catastrophic sync failure.
        """
        threshold = QualityThresholds.ORPHAN_BOOKING_RATE_PCT
        total     = self.conn.scalar("SELECT COUNT(*) FROM fct_sessions")

        if total == 0:
            return CheckResult(
                name    = "Orphan Booking Rate",
                passed  = False,
                message = "fct_sessions is empty — cannot evaluate orphan rate.",
            )

        orphans = self.conn.scalar("""
            SELECT COUNT(*)
            FROM       fct_sessions fs
            LEFT JOIN  dim_users    du ON fs.user_id = du.user_id
            WHERE du.user_id IS NULL
        """)
        rate = 100.0 * orphans / total

        if rate > threshold:
            return CheckResult(
                name    = "Orphan Booking Rate",
                passed  = False,
                message = f"Rate {rate:.2f}% exceeds threshold {threshold}% "
                          f"({orphans} orphan(s) out of {total} sessions).",
            )
        return CheckResult(
            name    = "Orphan Booking Rate",
            passed  = True,
            message = f"Rate {rate:.2f}% is within threshold {threshold}% "
                      f"({orphans} orphan(s) out of {total} sessions).",
        )

    def check_no_unknown_mentors(self) -> CheckResult:
        """
        FAIL if any session references a mentor_id not present in dim_mentors.
        We maintain the complete mentor roster — any unknown ID is corruption,
        not lag.
        """
        unknown_count = self.conn.scalar("""
            SELECT COUNT(DISTINCT fs.mentor_id)
            FROM       fct_sessions fs
            LEFT JOIN  dim_mentors  dm ON fs.mentor_id = dm.mentor_id
            WHERE dm.mentor_id IS NULL
        """)

        if unknown_count > 0:
            unknown_ids = (
                self.conn.query("""
                    SELECT DISTINCT fs.mentor_id
                    FROM       fct_sessions fs
                    LEFT JOIN  dim_mentors  dm ON fs.mentor_id = dm.mentor_id
                    WHERE dm.mentor_id IS NULL
                """)["mentor_id"]
                .tolist()
            )
            return CheckResult(
                name    = "No Unknown Mentor IDs",
                passed  = False,
                message = f"{unknown_count} unrecognised mentor_id(s) in fct_sessions: "
                          f"{', '.join(str(i) for i in unknown_ids)}.",
            )
        return CheckResult(
            name    = "No Unknown Mentor IDs",
            passed  = True,
            message = "All mentor_ids in fct_sessions are present in dim_mentors.",
        )

    # ------------------------------------------------------------------
    # Orchestration
    # ------------------------------------------------------------------

    def run_all(self) -> list[CheckResult]:
        """
        Execute every registered check and log the outcome.
        Returns the full list of CheckResult objects for the caller to inspect.
        """
        log.info("Running data quality checks …")
        results = [check() for check in self._checks]

        for result in results:
            if result.passed:
                log.info("  ✓ PASS  [%s] %s", result.name, result.message)
            else:
                log.error("  ✗ FAIL  [%s] %s", result.name, result.message)

        return results

    @staticmethod
    def all_passed(results: list[CheckResult]) -> bool:
        """Return True only if every check in the list passed."""
        return all(r.passed for r in results)
