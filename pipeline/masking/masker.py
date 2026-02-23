"""PII masking facade module."""

import logging

import pandas as pd

from pipeline.masking.report_builder import build_masked_sample_report
from pipeline.masking.transformers import mask_dataset
from pipeline.utils import Config

logger = logging.getLogger("pii_pipeline.masker")


class PIIMasker:
    """Mask sensitive fields while preserving analytical utility."""

    def __init__(self, config: Config):
        """Initialize masker with shared configuration."""
        self.config = config

    def mask(self, df: pd.DataFrame) -> pd.DataFrame:
        """Mask PII fields in a DataFrame and cache output stats."""
        logger.info("Starting PII masking")
        result = mask_dataset(df, self.config.as_dict())
        logger.info("Masking complete")
        return result

    def generate_report(
        self,
        original_df: pd.DataFrame,
        masked_df: pd.DataFrame,
        sample_size: int = 2,
    ) -> str:
        """Generate before/after masked sample report."""
        return build_masked_sample_report(original_df, masked_df, sample_size)
