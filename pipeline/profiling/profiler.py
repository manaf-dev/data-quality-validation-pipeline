"""Data quality profiling module.

This module analyzes raw data to identify quality issues including:
- Completeness (missing values)
- Data type correctness
- Format inconsistencies
- Invalid values
- Uniqueness violations
- Categorical validity
"""

import logging
from typing import Any, Dict

import pandas as pd

from pipeline.profiling.analyzers import (
    analyze_categorical_validity,
    analyze_completeness,
    analyze_data_types,
    analyze_format_issues,
    analyze_invalid_values,
    analyze_uniqueness,
)
from pipeline.profiling.issues import categorize_severity, compile_issues
from pipeline.profiling.report_builder import build_data_quality_report
from pipeline.utils import Config, get_timestamp

logger = logging.getLogger("pii_pipeline.profiler")


class DataProfiler:
    """Profile data quality and generate report text."""

    def __init__(self, config: Config):
        self.config = config
        self.schema = config.get_schema() or {}
        self.profile_results = {}

    def profile(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Run complete profiling analysis and cache results."""
        logger.info("Starting data quality profiling")

        normalized_df = df.copy()
        normalized_df.columns = [str(col).strip() for col in normalized_df.columns]
        logger.info(
            "Profiling %d rows × %d columns",
            len(normalized_df),
            len(normalized_df.columns),
        )

        results = {
            "row_count": len(normalized_df),
            "column_count": len(normalized_df.columns),
            "completeness": analyze_completeness(normalized_df),
            "data_types": analyze_data_types(normalized_df, self.schema),
            "format_issues": analyze_format_issues(normalized_df),
            "uniqueness": analyze_uniqueness(normalized_df, self.schema),
            "invalid_values": analyze_invalid_values(normalized_df, self.schema),
            "categorical_validity": analyze_categorical_validity(
                normalized_df, self.schema
            ),
        }

        results["issues"] = compile_issues(results, normalized_df)
        results["severity"] = categorize_severity(results["issues"])

        self.profile_results = results
        logger.info("Profiling complete. Issues found: %d", len(results["issues"]))
        return self.profile_results

    def generate_report(self) -> str:
        """Generate text report from latest profile results."""
        return build_data_quality_report(self.profile_results, get_timestamp())
