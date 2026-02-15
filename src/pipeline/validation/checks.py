"""Pandera-based validation helpers."""

import re
from datetime import datetime
from typing import Any, Dict, List, Tuple

import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Return a normalized DataFrame copy with trimmed column names."""
    normalized = df.copy()
    normalized.columns = [str(col).strip() for col in normalized.columns]
    return normalized


def initialize_validation_results() -> Dict[str, Any]:
    """Create an empty validation results container."""
    return {
        "passed": [],
        "failed": [],
        "total_checks": 0,
        "pass_count": 0,
        "fail_count": 0,
        "pass_rate": 0.0,
        "failures_by_column": {},
        "failures_by_row": {},
        "row_count": 0,
        "passed_rows": 0,
        "failed_rows": 0,
    }


def build_validation_schema(
    schema_config: Dict[str, Dict[str, Any]],
    cleaning_imputation: Dict[str, Any] | None = None,
) -> Tuple[DataFrameSchema, Dict[str, str]]:
    """Build a Pandera DataFrame schema and check-name catalog from config.

    Returns:
        Tuple of (pandera schema, check catalog), where catalog maps
        "<column>|<check_name>" to a user-facing check message.
    """
    columns: Dict[str, Column] = {}
    check_catalog: Dict[str, str] = {}

    for column, rules in schema_config.items():
        checks: List[Check] = []
        expected_type = str(rules.get("type", "")).strip().lower()

        checks.append(
            Check(
                _build_type_checker(expected_type),
                element_wise=True,
                name=f"{column}_type_check",
            )
        )
        check_catalog[f"{column}|{column}_type_check"] = (
            f"Type validation failed for expected type '{expected_type}'"
        )

        if not bool(rules.get("nullable", True)):
            checks.append(
                Check(
                    _not_null_or_blank,
                    element_wise=True,
                    name=f"{column}_not_null_check",
                )
            )
            check_catalog[f"{column}|{column}_not_null_check"] = (
                "Value is null or empty"
            )

        if bool(rules.get("unique", False)):
            checks.append(Check(lambda s: ~s.duplicated(keep=False), name=f"{column}_unique_check"))
            check_catalog[f"{column}|{column}_unique_check"] = "Value is duplicated"

        if expected_type in {"int", "float"}:
            checks.append(
                Check(
                    _numeric_or_blank,
                    name=f"{column}_numeric_check",
                )
            )
            check_catalog[f"{column}|{column}_numeric_check"] = "Value is not numeric"

            if "min_value" in rules:
                min_value = float(rules["min_value"])
                checks.append(
                    Check(
                        _build_min_checker(min_value),
                        name=f"{column}_min_value_check",
                    )
                )
                check_catalog[f"{column}|{column}_min_value_check"] = (
                    f"Value is below minimum {min_value:g}"
                )

            if "max_value" in rules:
                max_value = float(rules["max_value"])
                checks.append(
                    Check(
                        _build_max_checker(max_value),
                        name=f"{column}_max_value_check",
                    )
                )
                check_catalog[f"{column}|{column}_max_value_check"] = (
                    f"Value is above maximum {max_value:g}"
                )

        if expected_type == "string":
            checks.append(
                Check(
                    _string_or_blank,
                    element_wise=True,
                    name=f"{column}_string_type_check",
                )
            )
            check_catalog[f"{column}|{column}_string_type_check"] = (
                "Value is not a string"
            )

            placeholder = _placeholder_for_column(column, cleaning_imputation)

            pattern = rules.get("pattern")
            if pattern:
                checks.append(
                    Check(
                        _build_pattern_checker(pattern, placeholder),
                        element_wise=True,
                        name=f"{column}_pattern_check",
                    )
                )
                check_catalog[f"{column}|{column}_pattern_check"] = (
                    f"Value does not match pattern {pattern}"
                )

            min_length = rules.get("min_length")
            if min_length is not None:
                checks.append(
                    Check(
                        _build_min_length_checker(int(min_length), placeholder),
                        element_wise=True,
                        name=f"{column}_min_length_check",
                    )
                )
                check_catalog[f"{column}|{column}_min_length_check"] = (
                    f"Value is shorter than {int(min_length)}"
                )

            max_length = rules.get("max_length")
            if max_length is not None:
                checks.append(
                    Check(
                        _build_max_length_checker(int(max_length), placeholder),
                        element_wise=True,
                        name=f"{column}_max_length_check",
                    )
                )
                check_catalog[f"{column}|{column}_max_length_check"] = (
                    f"Value is longer than {int(max_length)}"
                )

            allowed_values = rules.get("allowed_values")
            if allowed_values:
                checks.append(
                    Check(
                        _build_allowed_values_checker(
                            allowed_values,
                            placeholder,
                        ),
                        element_wise=True,
                        name=f"{column}_allowed_values_check",
                    )
                )
                check_catalog[f"{column}|{column}_allowed_values_check"] = (
                    f"Value is not in allowed set {allowed_values}"
                )

        if expected_type == "date":
            date_format = str(rules.get("format", "%Y-%m-%d"))
            checks.append(
                Check(
                    _build_date_format_checker(date_format),
                    element_wise=True,
                    name=f"{column}_date_format_check",
                )
            )
            check_catalog[f"{column}|{column}_date_format_check"] = (
                f"Invalid date (expected format: {date_format})"
            )

            max_age_years = rules.get("max_age_years")
            if max_age_years is not None:
                checks.append(
                    Check(
                        _build_max_age_checker(date_format, int(max_age_years)),
                        element_wise=True,
                        name=f"{column}_max_age_check",
                    )
                )
                check_catalog[f"{column}|{column}_max_age_check"] = (
                    f"Date implies age greater than {int(max_age_years)}"
                )

        columns[column] = Column(
            dtype=None,
            checks=checks,
            required=True,
            nullable=True,
            coerce=False,
        )

    schema = DataFrameSchema(columns=columns, strict=False, ordered=False)
    return schema, check_catalog


def execute_validation(
    df: pd.DataFrame,
    schema: DataFrameSchema,
) -> pd.DataFrame:
    """Run lazy Pandera validation and return failure cases DataFrame."""
    try:
        schema.validate(df, lazy=True)
        return pd.DataFrame()
    except pa.errors.SchemaErrors as exc:
        return exc.failure_cases.copy()


def finalize_validation_results(
    results: Dict[str, Any],
    df: pd.DataFrame,
    failure_cases: pd.DataFrame,
    check_catalog: Dict[str, str],
) -> Dict[str, Any]:
    """Build standardized validation output from Pandera failure cases."""
    if not failure_cases.empty:
        for _, failure in failure_cases.iterrows():
            column = _normalize_column_name(failure.get("column"))
            check_name = _normalize_check_name(failure.get("check"), column)
            row_idx = _normalize_row_index(failure.get("index"))
            row_number = row_idx + 1 if row_idx is not None else "N/A"
            failure_value = failure.get("failure_case", "N/A")

            message = check_catalog.get(
                f"{column}|{check_name}",
                _build_default_message(column, check_name),
            )

            results["failed"].append(
                {
                    "check": check_name,
                    "column": column,
                    "message": message,
                    "failed_rows": [] if row_idx is None else [row_idx],
                    "examples": [failure_value],
                }
            )

            results["failures_by_column"].setdefault(column, []).append(
                {
                    "row_number": row_number,
                    "value": failure_value,
                    "message": message,
                }
            )

            if row_number != "N/A":
                results["failures_by_row"].setdefault(row_number, []).append(
                    {
                        "column": column,
                        "check": check_name,
                        "message": message,
                        "value": failure_value,
                    }
                )

    failed_check_keys = {
        f"{failure['column']}|{failure['check']}" for failure in results["failed"]
    }
    total_checks = len(check_catalog)
    fail_count = len(failed_check_keys)
    pass_count = max(total_checks - fail_count, 0)

    failed_rows = sorted(results["failures_by_row"].keys())

    results["total_checks"] = total_checks
    results["fail_count"] = fail_count
    results["pass_count"] = pass_count
    results["pass_rate"] = (pass_count / total_checks * 100.0) if total_checks else 0.0
    results["row_count"] = len(df)
    results["failed_rows"] = len(failed_rows)
    results["passed_rows"] = len(df) - len(failed_rows)

    for check_key, message in check_catalog.items():
        if check_key in failed_check_keys:
            continue

        column, check_name = check_key.split("|", 1)
        results["passed"].append(
            {
                "check": check_name,
                "column": column,
                "message": message.replace("failed", "passed"),
            }
        )

    return results


def _normalize_column_name(column_value: Any) -> str:
    """Normalize Pandera column value to a display string."""
    if column_value is None:
        return "__dataframe__"
    text = str(column_value).strip()
    return text if text else "__dataframe__"


def _normalize_check_name(check_value: Any, column: str) -> str:
    """Normalize Pandera check value to a predictable check name."""
    if check_value is None:
        return f"{column}_check"
    text = str(check_value).strip()
    return text if text else f"{column}_check"


def _normalize_row_index(index_value: Any) -> int | None:
    """Convert Pandera failure index to integer row index when possible."""
    if index_value is None or pd.isna(index_value):
        return None
    try:
        return int(index_value)
    except (TypeError, ValueError):
        return None


def _build_default_message(column: str, check_name: str) -> str:
    """Build fallback message for checks not found in the catalog."""
    return f"Validation failed for {column} ({check_name})"


def _is_missing(value: Any) -> bool:
    """Determine whether a value should be treated as missing."""
    if pd.isna(value):
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def _not_null_or_blank(value: Any) -> bool:
    """Check that value is neither null nor blank."""
    return not _is_missing(value)


def _string_or_blank(value: Any) -> bool:
    """Check that non-missing values are strings."""
    if _is_missing(value):
        return True
    return isinstance(value, str)


def _numeric_or_blank(series: pd.Series) -> pd.Series:
    """Check that each non-missing value in a series is numeric."""
    series_as_str = series.astype(str)
    blank_mask = series.isna() | series_as_str.str.strip().eq("")
    numeric_mask = pd.to_numeric(series, errors="coerce").notna()
    return blank_mask | numeric_mask


def _build_type_checker(expected_type: str):
    """Create element-wise type checker by expected semantic type."""

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True

        if expected_type == "int":
            try:
                number = float(value)
                return number.is_integer()
            except (TypeError, ValueError):
                return False

        if expected_type == "float":
            try:
                float(value)
                return True
            except (TypeError, ValueError):
                return False

        if expected_type in {"string", "date"}:
            return isinstance(value, str)

        return True

    return check


def _build_min_checker(min_value: float):
    """Create series-level minimum-value checker."""

    def check(series: pd.Series) -> pd.Series:
        numeric_series = pd.to_numeric(series, errors="coerce")
        blank_mask = series.isna() | series.astype(str).str.strip().eq("")
        return blank_mask | numeric_series.ge(min_value)

    return check


def _build_max_checker(max_value: float):
    """Create series-level maximum-value checker."""

    def check(series: pd.Series) -> pd.Series:
        numeric_series = pd.to_numeric(series, errors="coerce")
        blank_mask = series.isna() | series.astype(str).str.strip().eq("")
        return blank_mask | numeric_series.le(max_value)

    return check


def _build_pattern_checker(pattern: str, placeholder: str | None):
    """Create regex checker while allowing configured placeholders."""
    compiled = re.compile(pattern)

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True
        text = str(value).strip()
        if placeholder is not None and text == placeholder:
            return True
        return bool(compiled.match(text))

    return check


def _build_min_length_checker(min_length: int, placeholder: str | None):
    """Create string minimum length checker."""

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True
        text = str(value).strip()
        if placeholder is not None and text == placeholder:
            return True
        return len(text) >= min_length

    return check


def _build_max_length_checker(max_length: int, placeholder: str | None):
    """Create string maximum length checker."""

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True
        text = str(value).strip()
        if placeholder is not None and text == placeholder:
            return True
        return len(text) <= max_length

    return check


def _build_allowed_values_checker(
    allowed_values: List[Any],
    placeholder: str | None,
):
    """Create checker for allowed categorical values."""
    normalized = {str(value).strip().lower() for value in allowed_values}
    if placeholder is not None:
        normalized.add(str(placeholder).strip().lower())

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True
        return str(value).strip().lower() in normalized

    return check


def _build_date_format_checker(date_format: str):
    """Create strict date-format checker."""

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True

        text = str(value).strip()
        if "invalid" in text.lower():
            return False

        try:
            datetime.strptime(text, date_format)
            return True
        except (ValueError, TypeError):
            return False

    return check


def _build_max_age_checker(date_format: str, max_age_years: int):
    """Create checker that enforces date-based age upper bound."""
    today = datetime.now().date()

    def check(value: Any) -> bool:
        if _is_missing(value):
            return True
        text = str(value).strip()

        try:
            date_value = datetime.strptime(text, date_format).date()
        except (ValueError, TypeError):
            return True

        age = today.year - date_value.year - (
            (today.month, today.day) < (date_value.month, date_value.day)
        )
        return age <= max_age_years

    return check


def _placeholder_for_column(
    column: str,
    cleaning_imputation: Dict[str, Any] | None,
) -> str | None:
    """Return configured placeholder for a column, if available."""
    if not cleaning_imputation:
        return None
    value = cleaning_imputation.get(column)
    if value is None:
        return None
    return str(value).strip()
