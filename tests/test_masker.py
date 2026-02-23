"""Unit tests for PII masking."""

import pandas as pd

from pipeline.cleaning.cleaner import DataCleaner
from pipeline.masking.masker import PIIMasker


def test_masker_masks_configured_fields(config, raw_df: pd.DataFrame) -> None:
    """Masker should transform sensitive columns while preserving structure."""
    cleaned_df = DataCleaner(config).clean(raw_df)
    masker = PIIMasker(config)

    masked_df = masker.mask(cleaned_df)

    assert len(masked_df) == len(cleaned_df)
    assert list(masked_df.columns) == list(cleaned_df.columns)

    assert masked_df["first_name"].dropna().astype(str).str.contains(r"\*").all()
    assert masked_df["last_name"].dropna().astype(str).str.contains(r"\*").all()
    assert masked_df["email"].dropna().astype(str).str.contains("@").all()
    assert masked_df["phone"].dropna().astype(str).str.match(r"^\*\*\*-\*\*\*-\d{4}$").all()
    assert masked_df["date_of_birth"].dropna().astype(str).str.match(r"^\d{4}-\*\*-\*\*$").all()
    assert (masked_df["address"].dropna().astype(str) == "[MASKED ADDRESS]").all()


def test_masker_generate_report_contains_before_after(config, raw_df: pd.DataFrame) -> None:
    """Masked sample report should include before and after sections."""
    cleaned_df = DataCleaner(config).clean(raw_df)
    masker = PIIMasker(config)
    masked_df = masker.mask(cleaned_df)

    report = masker.generate_report(cleaned_df, masked_df, sample_size=2)

    assert "BEFORE MASKING" in report
    assert "AFTER MASKING" in report
    assert "ANALYSIS:" in report
    assert "ANALYSIS:" in report
