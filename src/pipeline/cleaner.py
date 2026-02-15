"""Data cleaning facade module."""

import logging
from typing import Any, Dict

import pandas as pd

from src.pipeline.cleaning.report_builder import build_cleaning_log
from src.pipeline.cleaning.transformers import clean_dataset
from src.pipeline.utils import Config

logger = logging.getLogger("pii_pipeline.cleaner")


class DataCleaner:
    """Clean raw customer data with deterministic, logged transformations."""

    def __init__(self, config: Config):
        """Initialize cleaner with configuration manager."""
        self.config = config
        self.results = {}

    def clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean a DataFrame and cache cleaning statistics."""
        logger.info("Starting data cleaning")
        cleaned_df, stats = clean_dataset(df, self.config.as_dict())
        self.results = {
            "cleaning_stats": stats,
            "row_count": len(cleaned_df),
            "column_count": len(cleaned_df.columns),
        }
        logger.info("Data cleaning complete")
        return cleaned_df

    def generate_report(
        self,
        pre_validation: Dict[str, Any],
        post_validation: Dict[str, Any],
    ) -> str:
        """Generate cleaning log report from cached stats and validation deltas."""
        return build_cleaning_log(
            cleaning_stats=self.results.get("cleaning_stats", {}),
            pre_validation=pre_validation,
            post_validation=post_validation,
            output_rows=self.results.get("row_count", 0),
            output_cols=self.results.get("column_count", 0),
        )
