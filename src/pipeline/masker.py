"""PII masking facade module."""

import logging
from typing import Any, Dict

import pandas as pd

from src.pipeline.masking.report_builder import build_masked_sample_report
from src.pipeline.masking.transformers import mask_dataset
from src.pipeline.utils import Config

logger = logging.getLogger("pii_pipeline.masker")


class PIIMasker:
    """Mask sensitive fields while preserving analytical utility."""

    def __init__(self, config: Config):
        """Initialize masker with shared configuration."""
        self.config = config
        self.results: Dict[str, Any] = {}

    def mask(self, df: pd.DataFrame) -> pd.DataFrame:
        """Mask PII fields in a DataFrame and cache output stats."""
        logger.info("Starting PII masking")
        masked_df = mask_dataset(df, self.config.as_dict())
        self.results = {
            "row_count": len(masked_df),
            "column_count": len(masked_df.columns),
        }
        logger.info("PII masking complete")
        return masked_df

    def generate_report(
        self,
        original_df: pd.DataFrame,
        masked_df: pd.DataFrame,
        sample_size: int = 2,
    ) -> str:
        """Generate before/after masked sample report."""
        return build_masked_sample_report(original_df, masked_df, sample_size)
