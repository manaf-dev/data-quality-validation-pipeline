"""Data validation facade module."""

import logging
from typing import Any, Dict

import pandas as pd

from src.pipeline.utils import Config
from src.pipeline.validation.checks import (
    finalize_validation_results,
    initialize_validation_results,
    normalize_dataframe,
    validate_allowed_values,
    validate_date,
    validate_nullability,
    validate_pattern,
    validate_range,
    validate_string_length,
    validate_type,
    validate_uniqueness,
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
        """Run validation and cache results."""
        logger.info("Starting data validation")
        normalized_df = normalize_dataframe(df)
        results = initialize_validation_results()

        for column in normalized_df.columns:
            if column not in self.schema:
                logger.warning("No schema defined for column: %s", column)
                continue

            col_schema = self.schema[column]
            validate_type(normalized_df, column, col_schema, results)
            validate_nullability(normalized_df, column, col_schema, results)
            validate_uniqueness(normalized_df, column, col_schema, results)
            validate_range(normalized_df, column, col_schema, results)
            validate_pattern(
                normalized_df,
                column,
                col_schema,
                results,
                self.cleaning_imputation,
            )
            validate_allowed_values(
                normalized_df,
                column,
                col_schema,
                results,
                self.cleaning_imputation,
            )
            validate_string_length(
                normalized_df,
                column,
                col_schema,
                results,
                self.cleaning_imputation,
            )
            validate_date(normalized_df, column, col_schema, results)

        self.validation_results = finalize_validation_results(results, normalized_df)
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
