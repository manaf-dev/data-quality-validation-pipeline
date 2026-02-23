"""Unit tests for data cleaning."""

import pandas as pd

from pipeline.cleaning.cleaner import DataCleaner


def test_cleaner_applies_expected_transforms(config, raw_df: pd.DataFrame) -> None:
    """Cleaner should normalize and reduce invalid rows deterministically."""
    cleaner = DataCleaner(config)

    cleaned_df = cleaner.clean(raw_df)

    assert len(cleaned_df) <= len(raw_df)
    normalized_raw_columns = {str(col).strip() for col in raw_df.columns}
    assert set(cleaned_df.columns) == normalized_raw_columns

    phone_non_null = cleaned_df["phone"].dropna().astype(str)
    assert phone_non_null.str.match(r"^\d{3}-\d{3}-\d{4}$").all()

    created_non_null = cleaned_df["created_date"].dropna().astype(str)
    dob_non_null = cleaned_df["date_of_birth"].dropna().astype(str)
    assert created_non_null.str.match(r"^\d{4}-\d{2}-\d{2}$").all()
    assert dob_non_null.str.match(r"^\d{4}-\d{2}-\d{2}$").all()


def test_cleaner_tracks_stats_and_imputations(config, raw_df: pd.DataFrame) -> None:
    """Cleaner should expose stats and configured missing-value actions."""
    cleaner = DataCleaner(config)

    cleaned_df = cleaner.clean(raw_df)
    stats = cleaner.results.get("cleaning_stats", {})

    assert cleaner.results.get("row_count") == len(cleaned_df)
    assert "missing_value_actions" in stats
    assert isinstance(stats["missing_value_actions"], dict)

    for column in ["first_name", "last_name", "address", "income", "account_status"]:
        assert cleaned_df[column].isna().sum() == 0
        assert cleaned_df[column].isna().sum() == 0
