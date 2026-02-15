"""Data validation facade module using Pandera."""

import logging
from typing import Any, Dict

import pandas as pd

from src.pipeline.utils import Config
from src.pipeline.validation.checks import (
    build_validation_schema,
    execute_validation,
    finalize_validation_results,
    initialize_validation_results,
    normalize_dataframe,
)
from src.pipeline.validation.report_builder import build_validation_report

logger = logging.getLogger("pii_pipeline.validator")


class DataValidator:
    """Validate customer datasets against configured schema rules."""

    def __init__(self, config: Config):
        """Initialize validator with shared configuration."""
        self.config = config
        self.schema = config.get_schema() or {}
        self.cleaning_imputation = (
            self.config.get("cleaning.missing_values.imputation", {}) or {}
        )
        self.validation_results: Dict[str, Any] = {}

    def validate(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Run Pandera validation and cache results."""
        logger.info("Starting data validation")

        normalized_df = normalize_dataframe(df)
        results = initialize_validation_results()
        schema, check_catalog = build_validation_schema(
            self.schema,
            self.cleaning_imputation,
        )

        failure_cases = execute_validation(normalized_df, schema)
        self.validation_results = finalize_validation_results(
            results,
            normalized_df,
            failure_cases,
            check_catalog,
        )

        logger.info(
            "Validation complete: %d/%d checks passed (%.1f%%)",
            self.validation_results.get("pass_count", 0),
            self.validation_results.get("total_checks", 0),
            self.validation_results.get("pass_rate", 0.0),
        )

        return self.validation_results

    def generate_report(self) -> str:
        """Generate validation text report from latest results."""
        return build_validation_report(self.validation_results)
