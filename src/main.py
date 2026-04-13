"""
main.py
=======
Mentorship Marketplace — Pipeline Entrypoint

This is the only file you need to run. Everything else is wired together here.

The Pipeline class orchestrates the four stages in order:
  1. Ingest    — load raw files, normalise types, stage into DuckDB
  2. Model     — build dim_users, dim_mentors, fct_sessions from SQL
  3. Validate  — run three data quality gates; halt on failure
  4. Analyse   — answer the CEO's rebooking-rate question

Usage:
    # Full pipeline
    python src/main.py

    # Quality checks only (against an existing warehouse, no re-ingestion)
    python src/main.py --validate-only
"""

import argparse
import logging
import sys
from pathlib import Path

# Make the src/ package importable regardless of working directory
sys.path.insert(0, str(Path(__file__).resolve().parent))

from analysis.reporter import AnalysisReporter
from config import Paths
from ingestion.loader import RawDataLoader
from ingestion.stager import DataStager
from modelling.builder import ModelBuilder
from validation.checker import QualityChecker
from warehouse.connection import WarehouseConnection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


class Pipeline:
    """
    Top-level orchestrator for the Mentorship Marketplace data pipeline.

    The Pipeline knows the order of operations and which classes to call.
    It does not know the implementation details of any stage — that
    knowledge lives exclusively in the relevant module.

    To add a new stage: create a class in the appropriate module,
    import it here, and call it in _run_full_pipeline at the right position.
    """

    def __init__(self, validate_only: bool = False) -> None:
        self.validate_only = validate_only

    def run(self) -> int:
        """Execute the pipeline. Returns 0 on success, 1 on failure."""
        log.info("=" * 60)
        log.info("Mentorship Marketplace — Data Pipeline")
        log.info("=" * 60)

        if self.validate_only:
            return self._run_validation_only()
        return self._run_full_pipeline()

    # ------------------------------------------------------------------
    # Pipeline modes
    # ------------------------------------------------------------------

    def _run_full_pipeline(self) -> int:
        with WarehouseConnection(Paths.DB) as conn:

            # Stage 1: Ingest
            raw_data = RawDataLoader().load_all()
            DataStager(conn).stage_all(raw_data)

            # Stage 2: Model
            ModelBuilder(conn).build_all()

            # Stage 3: Validate
            results = QualityChecker(conn).run_all()
            if not QualityChecker.all_passed(results):
                log.error("Pipeline halted — one or more quality checks failed.")
                return 1

            # Stage 4: Analyse
            reporter = AnalysisReporter(conn)
            AnalysisReporter.print_rebooking_report(reporter.rebooking_rate_by_tier())

        log.info("Pipeline complete ✓")
        return 0

    def _run_validation_only(self) -> int:
        if not Paths.DB.exists():
            log.error(
                "Warehouse not found at %s — run without --validate-only first.",
                Paths.DB,
            )
            return 1

        with WarehouseConnection(Paths.DB, read_only=True) as conn:
            results = QualityChecker(conn).run_all()
            passed  = QualityChecker.all_passed(results)

        if passed:
            log.info("All checks passed ✓")
            return 0

        log.error("One or more checks failed.")
        return 1


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Mentorship Marketplace Data Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python src/main.py                  # full pipeline\n"
            "  python src/main.py --validate-only  # quality checks only\n"
        ),
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Run quality checks against an existing warehouse without re-ingesting.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    sys.exit(Pipeline(validate_only=args.validate_only).run())
