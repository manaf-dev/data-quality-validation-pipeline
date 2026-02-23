"""Unit tests for data cleaning."""

import pandas as pd

from pipeline.cleaning.cleaner import DataCleaner


def test_cleaner_applies_expected_transforms(config, raw_df: pd.DataFrame) -> None:
    """Cleaner should normalize and reduce invalid rows deterministically."""
    cleaner = DataCleaner(config)

    cleaned_df = cleaner.clean(raw_df)

    assert len(cleaned_df) <= len(raw_df)
    normalized_raw_columns = [str(col).strip() for col in raw_df.columns]
    for column in normalized_raw_columns:
        assert column in cleaned_df.columns

    assert "date_of_birth_invalid_flag" in cleaned_df.columns
    assert "created_date_invalid_flag" in cleaned_df.columns

    phone_non_null = cleaned_df["phone"].dropna().astype(str)
    assert phone_non_null.str.match(r"^\d{3}-\d{3}-\d{4}$").all()

    created_non_null = cleaned_df["created_date"].dropna().astype(str)
    dob_non_null = cleaned_df["date_of_birth"].dropna().astype(str)
    assert created_non_null.str.match(r"^(\d{4}-\d{2}-\d{2}|\[UNKNOWN\])$").all()
    assert dob_non_null.str.match(r"^(\d{4}-\d{2}-\d{2}|\[UNKNOWN\])$").all()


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


def test_cleaner_sets_invalid_date_flags(config, raw_df: pd.DataFrame) -> None:
    """Invalid date rows should be flagged and imputed."""
    cleaner = DataCleaner(config)
    cleaned_df = cleaner.clean(raw_df)
    stats = cleaner.results.get("cleaning_stats", {})
    invalid_actions = stats.get("invalid_date_actions", {})

    assert int(cleaned_df["date_of_birth_invalid_flag"].sum()) == 1
    assert int(cleaned_df["created_date_invalid_flag"].sum()) == 1
    assert cleaned_df.loc[
        cleaned_df["date_of_birth_invalid_flag"], "date_of_birth"
    ].eq("[UNKNOWN]").all()
    assert cleaned_df.loc[
        cleaned_df["created_date_invalid_flag"], "created_date"
    ].eq("[UNKNOWN]").all()

    assert "date_of_birth" in invalid_actions
    assert "created_date" in invalid_actions


def test_cleaner_normalizes_invalid_allowed_values(config, raw_df: pd.DataFrame) -> None:
    """Invalid categorical values should be replaced with configured placeholders."""
    cleaner = DataCleaner(config)
    cleaned_df = cleaner.clean(raw_df)
    stats = cleaner.results.get("cleaning_stats", {})
    categorical_actions = stats.get("invalid_categorical_actions", {})

    assert cleaned_df.loc[1, "account_status"] == "[UNKNOWN]"
    assert "account_status" in categorical_actions
    assert categorical_actions["account_status"]["normalized_rows"] >= 1
