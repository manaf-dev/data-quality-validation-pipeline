"""Data validation facade module."""

import logging
from typing import Any, Dict

import pandas as pd

from pipeline.utils import Config
from pipeline.validation.checks import run_validation
from pipeline.validation.report_builder import build_validation_report

logger = logging.getLogger("pii_pipeline.validator")


class DataValidator:
    """Validate customer datasets against configured schema rules."""

    def __init__(self, config: Config):
        self.config = config
        self.schema = config.get_schema() or {}
        self.cleaning_imputation = (
            self.config.get("cleaning.missing_values.imputation", {}) or {}
        )
        self.validation_results: Dict[str, Any] = {}

    def validate(self, df: pd.DataFrame) -> Dict[str, Any]:
        logger.info("Starting validation (%d rows)", len(df))
        report, row_count = run_validation(
            df,
            schema_config=self.schema,
            cleaning_imputation=self.cleaning_imputation,
        )
        self.validation_results = report.as_legacy_dict(row_count)
        logger.info(
            "Validation complete - passed_rows=%d failed_rows=%d",
            self.validation_results["passed_rows"],
            self.validation_results["failed_rows"],
        )
        return self.validation_results

    def generate_report(self) -> str:
        return build_validation_report(self.validation_results)
