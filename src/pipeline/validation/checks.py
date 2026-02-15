"""Validation helper functions inspired by Great Expectations-style checks."""

from datetime import datetime
from typing import Any, Dict, List

import pandas as pd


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


def validate_type(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
) -> None:
    """Validate that a column's dtype is compatible with schema type."""
    expected_type = col_schema.get("type")
    if not expected_type:
        return

    actual_dtype = str(df[column].dtype)
    actual_dtype_lower = actual_dtype.lower()
    type_valid = False
    if expected_type == "int" and "int" in actual_dtype_lower:
        type_valid = True
    elif expected_type == "float" and (
        "float" in actual_dtype_lower
        or "int" in actual_dtype_lower
        or "int64" in actual_dtype_lower
    ):
        type_valid = True
    elif expected_type == "string" and (
        "object" in actual_dtype_lower
        or "string" in actual_dtype_lower
        or actual_dtype_lower == "str"
    ):
        type_valid = True
    elif expected_type == "date":
        type_valid = True

    check_name = f"{column}_type_check"
    if type_valid:
        record_pass(
            results,
            check_name,
            column,
            f"Type validation passed (expected: {expected_type})",
        )
    else:
        record_fail(
            results,
            check_name,
            column,
            f"Type mismatch: expected {expected_type}, got {actual_dtype}",
            failed_rows=df.index.tolist(),
        )


def validate_nullability(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
) -> None:
    """Validate nullable/non-nullable constraint for a column."""
    nullable = col_schema.get("nullable", True)
    if nullable:
        return

    null_mask = df[column].isna() | df[column].astype(str).str.strip().eq("")
    null_count = int(null_mask.sum())
    null_rows = df[null_mask].index.tolist()

    check_name = f"{column}_not_null_check"
    if null_count == 0:
        record_pass(
            results,
            check_name,
            column,
            f"No null values found ({len(df)} rows checked)",
        )
    else:
        record_fail(
            results,
            check_name,
            column,
            f"{null_count} null values found (should be non-null)",
            failed_rows=null_rows,
            examples=["NULL"] * min(null_count, 3),
        )


def validate_uniqueness(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
) -> None:
    """Validate uniqueness constraint when enabled for a column."""
    if not col_schema.get("unique", False):
        return

    duplicates = df[df[column].duplicated(keep=False)]
    dup_count = len(duplicates)
    check_name = f"{column}_unique_check"

    if dup_count == 0:
        record_pass(results, check_name, column, f"All {len(df)} values are unique")
    else:
        dup_values = duplicates[column].unique().tolist()
        record_fail(
            results,
            check_name,
            column,
            f"{dup_count} duplicate values found (should be unique)",
            failed_rows=duplicates.index.tolist(),
            examples=dup_values[:3],
        )


def validate_range(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
) -> None:
    """Validate numeric min/max range checks for numeric columns."""
    if col_schema.get("type") not in ["int", "float"]:
        return

    numeric_series = pd.to_numeric(df[column], errors="coerce")
    min_value = col_schema.get("min_value")
    max_value = col_schema.get("max_value")

    if min_value is not None:
        below_min = df[numeric_series < min_value]
        check_name = f"{column}_min_value_check"
        if below_min.empty:
            record_pass(results, check_name, column, f"All values >= {min_value}")
        else:
            record_fail(
                results,
                check_name,
                column,
                f"{len(below_min)} values below minimum ({min_value})",
                failed_rows=below_min.index.tolist(),
                examples=below_min[column].head(3).tolist(),
            )

    if max_value is not None:
        above_max = df[numeric_series > max_value]
        check_name = f"{column}_max_value_check"
        if above_max.empty:
            record_pass(results, check_name, column, f"All values <= {max_value}")
        else:
            record_fail(
                results,
                check_name,
                column,
                f"{len(above_max)} values above maximum ({max_value})",
                failed_rows=above_max.index.tolist(),
                examples=above_max[column].head(3).tolist(),
            )


def validate_pattern(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
    cleaning_imputation: Dict[str, Any] | None = None,
) -> None:
    """Validate regex pattern constraints for string columns."""
    pattern = col_schema.get("pattern")
    if not pattern or col_schema.get("type") != "string":
        return

    placeholder = _placeholder_for_column(column, cleaning_imputation)
    non_null = df[df[column].notna() & ~df[column].astype(str).str.strip().eq("")][
        column
    ].astype(str)
    if non_null.empty:
        return

    if placeholder is not None:
        non_null = non_null[non_null.str.strip() != placeholder]
        if non_null.empty:
            check_name = f"{column}_pattern_check"
            record_pass(
                results,
                check_name,
                column,
                "Pattern check skipped for configured placeholder values",
            )
            return

    matches = non_null.str.match(pattern)
    invalid = non_null[~matches]
    check_name = f"{column}_pattern_check"

    if invalid.empty:
        record_pass(
            results, check_name, column, f"All {len(non_null)} values match pattern"
        )
    else:
        record_fail(
            results,
            check_name,
            column,
            f"{len(invalid)} values do not match pattern: {pattern}",
            failed_rows=invalid.index.tolist(),
            examples=invalid.head(3).tolist(),
        )


def validate_allowed_values(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
    cleaning_imputation: Dict[str, Any] | None = None,
) -> None:
    """Validate categorical allowed value list."""
    allowed_values = col_schema.get("allowed_values")
    if not allowed_values:
        return

    normalized_allowed = {str(value).strip().lower() for value in allowed_values}
    placeholder = _placeholder_for_column(column, cleaning_imputation)
    if placeholder is not None:
        normalized_allowed.add(str(placeholder).strip().lower())

    non_null = df[
        df[column].notna() & ~df[column].astype(str).str.strip().eq("")
    ].copy()
    invalid_mask = ~non_null[column].astype(str).str.strip().str.lower().isin(
        normalized_allowed
    )
    invalid = non_null[invalid_mask]

    check_name = f"{column}_allowed_values_check"
    if invalid.empty:
        record_pass(
            results, check_name, column, f"All values in allowed set: {allowed_values}"
        )
    else:
        record_fail(
            results,
            check_name,
            column,
            f"{len(invalid)} values not in allowed set {allowed_values}",
            failed_rows=invalid.index.tolist(),
            examples=invalid[column].astype(str).unique().tolist()[:3],
        )


def validate_string_length(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
    cleaning_imputation: Dict[str, Any] | None = None,
) -> None:
    """Validate min/max string length constraints."""
    if col_schema.get("type") != "string":
        return

    min_length = col_schema.get("min_length")
    max_length = col_schema.get("max_length")
    non_null = df[df[column].notna() & ~df[column].astype(str).str.strip().eq("")][
        column
    ].astype(str)
    placeholder = _placeholder_for_column(column, cleaning_imputation)
    if placeholder is not None:
        non_null = non_null[non_null.str.strip() != placeholder]

    if non_null.empty:
        return

    if min_length is not None:
        too_short = non_null[non_null.str.len() < min_length]
        check_name = f"{column}_min_length_check"
        if too_short.empty:
            record_pass(
                results, check_name, column, f"All values >= {min_length} characters"
            )
        else:
            record_fail(
                results,
                check_name,
                column,
                f"{len(too_short)} values shorter than {min_length} characters",
                failed_rows=too_short.index.tolist(),
                examples=too_short.head(3).tolist(),
            )

    if max_length is not None:
        too_long = non_null[non_null.str.len() > max_length]
        check_name = f"{column}_max_length_check"
        if too_long.empty:
            record_pass(
                results, check_name, column, f"All values <= {max_length} characters"
            )
        else:
            record_fail(
                results,
                check_name,
                column,
                f"{len(too_long)} values longer than {max_length} characters",
                failed_rows=too_long.index.tolist(),
                examples=too_long.head(3).tolist(),
            )


def validate_date(
    df: pd.DataFrame,
    column: str,
    col_schema: Dict[str, Any],
    results: Dict[str, Any],
) -> None:
    """Validate date format and validity for date columns."""
    if col_schema.get("type") != "date":
        return

    expected_format = col_schema.get("format", "%Y-%m-%d")
    non_null = df[df[column].notna() & ~df[column].astype(str).str.strip().eq("")][
        column
    ].astype(str)
    if non_null.empty:
        return

    invalid_dates: List[str] = []
    invalid_indices: List[int] = []

    for idx, date_str in non_null.items():
        text = str(date_str).strip()
        if "invalid" in text.lower():
            invalid_dates.append(text)
            invalid_indices.append(int(idx))
            continue

        try:
            datetime.strptime(text, expected_format)
        except (ValueError, TypeError):
            invalid_dates.append(text)
            invalid_indices.append(int(idx))

    check_name = f"{column}_date_format_check"
    if not invalid_dates:
        record_pass(
            results,
            check_name,
            column,
            f"All {len(non_null)} dates in format {expected_format}",
        )
    else:
        record_fail(
            results,
            check_name,
            column,
            f"{len(invalid_dates)} invalid dates (expected format: {expected_format})",
            failed_rows=invalid_indices,
            examples=invalid_dates[:3],
        )


def record_pass(
    results: Dict[str, Any], check_name: str, column: str, message: str
) -> None:
    """Record a passed check in results."""
    results["passed"].append(
        {"check": check_name, "column": column, "message": message}
    )
    results["pass_count"] += 1
    results["total_checks"] += 1


def record_fail(
    results: Dict[str, Any],
    check_name: str,
    column: str,
    message: str,
    failed_rows: List[int] | None = None,
    examples: List[Any] | None = None,
) -> None:
    """Record a failed check in results."""
    results["failed"].append(
        {
            "check": check_name,
            "column": column,
            "message": message,
            "failed_rows": failed_rows or [],
            "examples": examples or [],
        }
    )
    results["fail_count"] += 1
    results["total_checks"] += 1


def finalize_validation_results(
    results: Dict[str, Any], df: pd.DataFrame
) -> Dict[str, Any]:
    """Finalize summaries and build compatibility views by column and row."""
    total_checks = results["total_checks"]
    results["pass_rate"] = (
        (results["pass_count"] / total_checks * 100) if total_checks else 0.0
    )

    organize_failures(results, df)

    failed_rows = set()
    for check_failure in results["failed"]:
        for row_idx in check_failure.get("failed_rows", []):
            failed_rows.add(int(row_idx) + 1)

    results["row_count"] = len(df)
    results["failed_rows"] = len(failed_rows)
    results["passed_rows"] = len(df) - results["failed_rows"]
    return results


def organize_failures(results: Dict[str, Any], df: pd.DataFrame) -> None:
    """Populate failures grouped by column and by row."""
    failures_by_column: Dict[str, List[Dict[str, Any]]] = {}
    failures_by_row: Dict[int, List[Dict[str, Any]]] = {}

    for failure in results["failed"]:
        column = failure["column"]
        failures_by_column.setdefault(column, [])

        failed_rows = failure.get("failed_rows", [])
        examples = failure.get("examples", [])

        if not failed_rows:
            failures_by_column[column].append(
                {
                    "row_number": "N/A",
                    "value": examples[0] if examples else "N/A",
                    "message": failure["message"],
                }
            )
            continue

        for index, row_idx in enumerate(failed_rows):
            row_number = int(row_idx) + 1
            if column in df.columns and row_idx in df.index:
                value = df.at[row_idx, column]
            elif index < len(examples):
                value = examples[index]
            else:
                value = "N/A"

            detail = {
                "row_number": row_number,
                "value": value,
                "message": failure["message"],
            }
            failures_by_column[column].append(detail)

            failures_by_row.setdefault(row_number, []).append(
                {
                    "column": column,
                    "check": failure["check"],
                    "message": failure["message"],
                    "value": value,
                }
            )

    results["failures_by_column"] = failures_by_column
    results["failures_by_row"] = failures_by_row


def _placeholder_for_column(
    column: str, cleaning_imputation: Dict[str, Any] | None
) -> str | None:
    """Get normalized configured placeholder for a column."""
    if not cleaning_imputation:
        return None
    value = cleaning_imputation.get(column)
    if value is None:
        return None
    return str(value).strip()
