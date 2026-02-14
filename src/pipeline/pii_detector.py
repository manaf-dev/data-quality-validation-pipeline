"""PII detection and risk assessment module.

This module identifies personally identifiable information (PII) in datasets
and assesses the risk of data exposure. Detects:
- Email addresses
- Phone numbers
- Names (first and last)
- Physical addresses
- Dates of birth
"""

import logging
from typing import Any, Dict

import pandas as pd

from src.pipeline.pii.detector import run_pii_detection
from src.pipeline.pii.report_builder import build_pii_detection_report
from src.pipeline.utils import Config

logger = logging.getLogger("pii_pipeline.pii_detector")


class PIIDetector:
    """Detect PII and generate a text report."""

    def __init__(self, config: Config):
        self.config = config
        self.schema = config.get_schema() or {}
        self.pii_config = config.get("pii", {})
        self.results: Dict[str, Any] = {}

    def detect(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Run PII detection and cache results."""
        logger.info("Starting PII detection")
        self.results = run_pii_detection(df, self.schema, self.pii_config)
        logger.info(
            "PII detection complete. rows_with_any_pii=%d of %d",
            self.results.get("rows_with_any_pii", 0),
            self.results.get("row_count", 0),
        )
        return self.results

    def generate_report(self) -> str:
        """Generate text report from latest detection results."""
        return build_pii_detection_report(self.results)
