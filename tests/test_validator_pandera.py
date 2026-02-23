"""Unit tests for Pandera-backed validation behavior."""

import pandas as pd

from pipeline.cleaning.cleaner import DataCleaner
from pipeline.validation.validator import DataValidator


def test_raw_validation_populates_failures_by_column(
    config,
    raw_df: pd.DataFrame,
) -> None:
    """Raw dataset should fail checks and expose grouped column failures."""
    validator = DataValidator(config)

    results = validator.validate(raw_df)

    assert results["row_count"] == len(raw_df)
    assert results["failed_rows"] > 0
    assert results["passed_rows"] + results["failed_rows"] == results["row_count"]
    assert results["failures_by_column"]

    # Known problematic columns in the raw dataset.
    assert "income" in results["failures_by_column"]
    assert "created_date" in results["failures_by_column"]

    for failures in results["failures_by_column"].values():
        assert failures
        for entry in failures:
            assert "row_number" in entry
            assert "message" in entry
            assert "value" in entry


def test_cleaned_validation_has_no_failures(config, raw_df: pd.DataFrame) -> None:
    """Cleaned dataset should have no error-level validation failures."""
    cleaner = DataCleaner(config)
    cleaned_df = cleaner.clean(raw_df)
    validator = DataValidator(config)

    results = validator.validate(cleaned_df)

    assert results["row_count"] == len(cleaned_df)
    assert results["failed_rows"] == 0
    assert results["passed_rows"] == len(cleaned_df)
    assert results["fail_count"] == 0


def test_duplicate_customer_id_is_flagged(config, raw_df: pd.DataFrame) -> None:
    """Uniqueness violations should be captured under customer_id failures."""
    cleaner = DataCleaner(config)
    cleaned_df = cleaner.clean(raw_df)

    duplicate_df = cleaned_df.copy()
    duplicate_df.loc[duplicate_df.index[0], "customer_id"] = duplicate_df.loc[
        duplicate_df.index[1], "customer_id"
    ]

    validator = DataValidator(config)
    results = validator.validate(duplicate_df)

    assert "customer_id" in results["failures_by_column"]
    customer_id_failures = results["failures_by_column"]["customer_id"]
    assert any("duplicate" in entry["message"].lower() for entry in customer_id_failures)


def test_validation_report_renders_failure_section(
    config,
    raw_df: pd.DataFrame,
) -> None:
    """Generated validation report should include failure details by column."""
    validator = DataValidator(config)
    validator.validate(raw_df)

    report = validator.generate_report()

    assert "VALIDATION RESULTS" in report
    assert "FAILURES BY COLUMN:" in report
    assert "income:" in report
    assert "- Row" in report


def test_warning_only_rows_are_not_counted_as_failed(config, raw_df: pd.DataFrame) -> None:
    """Warnings should be reported but should not increment failed_rows."""
    cleaner = DataCleaner(config)
    cleaned_df = cleaner.clean(raw_df)
    cleaned_df.loc[cleaned_df.index[0], "created_date"] = "2099-01-01"
    validator = DataValidator(config)

    results = validator.validate(cleaned_df)

    assert results["failed_rows"] == 0
    warning_entries = [
        entry
        for failures in results["failures_by_column"].values()
        for entry in failures
        if entry.get("severity") == "warning"
    ]
    assert warning_entries
