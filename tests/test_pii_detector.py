"""Unit tests for PII detection."""

import pandas as pd

from pipeline.pii.pii_main import PIIDetector


def test_pii_detector_finds_expected_pii_columns(config, raw_df: pd.DataFrame) -> None:
    """Detector should identify configured PII columns present in dataset."""
    detector = PIIDetector(config)

    results = detector.detect(raw_df)

    assert results["row_count"] == len(raw_df)
    assert "email" in results["pii_columns_detected"]
    assert "phone" in results["pii_columns_detected"]
    assert results["detected_pii"]["emails_found"]["count"] > 0
    assert results["detected_pii"]["phone_numbers_found"]["count"] > 0
    assert results["rows_with_any_pii"] > 0


def test_pii_detector_report_sections(config, raw_df: pd.DataFrame) -> None:
    """PII report should include risk, detection counts, and mitigation."""
    detector = PIIDetector(config)
    detector.detect(raw_df)

    report = detector.generate_report()

    assert "PII DETECTION REPORT" in report
    assert "RISK ASSESSMENT:" in report
    assert "DETECTED PII:" in report
    assert "EXPOSURE RISK:" in report
    assert "MITIGATION:" in report
    assert "MITIGATION:" in report
