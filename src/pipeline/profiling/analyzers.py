"""Low-level analyzers for data quality profiling."""

from __future__ import annotations

import re
from typing import Any, Dict, List

import pandas as pd

from src.pipeline.profiling.common import (
    calculate_age,
    detect_date_format,
    detect_phone_format,
    is_missing,
    normalize_pandas_dtype,
    parse_date,
    schema_expected_type,
)


def analyze_completeness(df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
    """Compute completeness percentage and missing count per column."""
    total = len(df)
    result = {}
    for col in df.columns:
        missing_mask = is_missing(df[col])
        missing_count = int(missing_mask.sum())
        completeness_pct = (total - missing_count) / total * 100 if total else 0.0
        result[col] = {
            "completeness_pct": round(completeness_pct, 1),
            "missing_count": missing_count,
        }
    return result


def analyze_data_types(
    df: pd.DataFrame, schema: Dict[str, Dict[str, Any]]
) -> Dict[str, Dict[str, Any]]:
    """Compare actual pandas-derived types with schema types."""
    result: Dict[str, Dict[str, Any]] = {}
    for col in df.columns:
        actual = normalize_pandas_dtype(str(df[col].dtype))
        expected = schema_expected_type(schema, col)
        matches = actual == expected
        if expected == "date" and actual == "string":
            matches = False
        result[col] = {"actual": actual, "expected": expected, "match": matches}
    return result


def analyze_format_issues(df: pd.DataFrame) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Profile observed format variants for phone and date columns."""
    format_issues: Dict[str, Dict[str, Dict[str, Any]]] = {}

    if "phone" in df.columns:
        phone_formats: Dict[str, Dict[str, Any]] = {}
        for value in df["phone"].dropna().astype(str).str.strip():
            bucket = detect_phone_format(value)
            _accumulate_bucket(phone_formats, bucket, value)
        format_issues["phone"] = phone_formats

    for col in ["date_of_birth", "created_date"]:
        if col not in df.columns:
            continue
        date_formats: Dict[str, Dict[str, Any]] = {}
        for value in df[col].dropna().astype(str).str.strip():
            bucket = detect_date_format(value)
            _accumulate_bucket(date_formats, bucket, value)
        format_issues[col] = date_formats

    return format_issues


def _accumulate_bucket(
    buckets: Dict[str, Dict[str, Any]], bucket: str, example_value: str
) -> None:
    if bucket not in buckets:
        buckets[bucket] = {"count": 0, "examples": []}
    buckets[bucket]["count"] += 1
    if len(buckets[bucket]["examples"]) < 2:
        buckets[bucket]["examples"].append(example_value)


def analyze_uniqueness(
    df: pd.DataFrame, schema: Dict[str, Dict[str, Any]]
) -> Dict[str, Dict[str, Any]]:
    """Compute uniqueness metrics and uniqueness violations."""
    result: Dict[str, Dict[str, Any]] = {}
    for col in df.columns:
        unique_count = int(df[col].nunique(dropna=True))
        non_missing_count = int((~is_missing(df[col])).sum())
        duplicates = max(non_missing_count - unique_count, 0)
        should_be_unique = bool(schema.get(col, {}).get("unique", False))

        examples: List[Any] = []
        if duplicates > 0:
            values = df[col].astype(str).str.strip()
            examples = values[values.duplicated(keep=False)].head(3).tolist()

        result[col] = {
            "unique_count": unique_count,
            "total_count": non_missing_count,
            "duplicates": duplicates,
            "is_unique": duplicates == 0,
            "should_be_unique": should_be_unique,
            "violation": should_be_unique and duplicates > 0,
            "examples": examples,
        }
    return result


def analyze_invalid_values(
    df: pd.DataFrame, schema: Dict[str, Dict[str, Any]]
) -> Dict[str, List[Dict[str, Any]]]:
    """Detect invalid values using schema-driven rules."""
    invalid: Dict[str, List[Dict[str, Any]]] = {}

    email_pattern = schema.get("email", {}).get("pattern")
    email_regex = re.compile(email_pattern) if email_pattern else None
    allowed_status = {
        str(v).strip().lower()
        for v in schema.get("account_status", {}).get("allowed_values", [])
    }
    max_age = int(schema.get("date_of_birth", {}).get("max_age_years", 150))
    income_min = schema.get("income", {}).get("min_value")
    income_max = schema.get("income", {}).get("max_value")

    def add_issue(column: str, row_idx: int, value: Any, reason: str) -> None:
        invalid.setdefault(column, [])
        if len(invalid[column]) < 5:
            invalid[column].append(
                {
                    "row": int(row_idx),
                    "customer_id": _row_identifier(df, row_idx),
                    "value": value,
                    "reason": reason,
                }
            )

    for idx, row in df.iterrows():
        _validate_customer_id(df, row, idx, add_issue)
        _validate_name_fields(row, idx, schema, add_issue)
        _validate_email(row, idx, email_regex, add_issue)
        _validate_phone(row, idx, add_issue)
        _validate_dates(row, idx, max_age, add_issue)
        _validate_address(row, idx, schema, add_issue)
        _validate_income(row, idx, income_min, income_max, add_issue)
        _validate_account_status(row, idx, allowed_status, add_issue)

    return invalid


def analyze_categorical_validity(
    df: pd.DataFrame, schema: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    """Validate observed categories against schema allowed values."""
    if "account_status" not in df.columns:
        return {}

    allowed_values = {
        str(v).strip().lower()
        for v in schema.get("account_status", {}).get("allowed_values", [])
    }
    values = df["account_status"].dropna().astype(str).str.strip().str.lower()
    actual = set(values.unique())
    unexpected = sorted(v for v in actual if v not in allowed_values)

    return {
        "account_status": {
            "allowed": sorted(allowed_values),
            "actual": sorted(actual),
            "unexpected": unexpected,
            "valid": len(unexpected) == 0,
        }
    }


def _row_identifier(df: pd.DataFrame, row_idx: int) -> Any:
    if "customer_id" in df.columns and row_idx in df.index:
        return df.at[row_idx, "customer_id"]
    return row_idx


def _validate_customer_id(
    df: pd.DataFrame, row: pd.Series, idx: int, add_issue: Any
) -> None:
    if "customer_id" not in df.columns:
        return
    raw = row.get("customer_id")
    value = pd.to_numeric(pd.Series([raw]), errors="coerce").iloc[0]
    if pd.isna(value) or value <= 0 or not float(value).is_integer():
        add_issue("customer_id", idx, raw, "Must be a unique positive integer")


def _validate_name_fields(
    row: pd.Series, idx: int, schema: Dict[str, Dict[str, Any]], add_issue: Any
) -> None:
    for col in ["first_name", "last_name"]:
        if col not in row.index:
            continue
        raw = row.get(col)
        if pd.isna(raw) or str(raw).strip() == "":
            add_issue(col, idx, raw, "Missing value")
            continue

        value = str(raw).strip()
        min_len = int(schema.get(col, {}).get("min_length", 2))
        max_len = int(schema.get(col, {}).get("max_length", 50))
        pattern = schema.get(col, {}).get("pattern")

        if not (min_len <= len(value) <= max_len):
            add_issue(col, idx, raw, f"Length must be between {min_len} and {max_len}")
        if pattern and re.fullmatch(pattern, value) is None:
            add_issue(col, idx, raw, "Must match configured name pattern")


def _validate_email(
    row: pd.Series, idx: int, email_regex: re.Pattern[str] | None, add_issue: Any
) -> None:
    if "email" not in row.index:
        return
    raw = row.get("email")
    if pd.isna(raw) or str(raw).strip() == "":
        add_issue("email", idx, raw, "Missing value")
        return
    value = str(raw).strip()
    if email_regex and email_regex.match(value) is None:
        add_issue("email", idx, raw, "Invalid email format")


def _validate_phone(row: pd.Series, idx: int, add_issue: Any) -> None:
    if "phone" not in row.index:
        return
    raw = row.get("phone")
    if pd.isna(raw) or str(raw).strip() == "":
        add_issue("phone", idx, raw, "Missing value")
        return
    digits = re.sub(r"\D", "", str(raw))
    if len(digits) != 10:
        add_issue("phone", idx, raw, "Phone must have 10 digits")


def _validate_dates(row: pd.Series, idx: int, max_age: int, add_issue: Any) -> None:
    if "date_of_birth" in row.index:
        dob_raw = row.get("date_of_birth")
        dob = parse_date(dob_raw)
        if dob is None:
            add_issue("date_of_birth", idx, dob_raw, "Invalid date")
        else:
            age = calculate_age(dob)
            if age > max_age:
                add_issue("date_of_birth", idx, dob_raw, f"Age > {max_age}")

    if "created_date" in row.index:
        created_raw = row.get("created_date")
        if parse_date(created_raw) is None:
            add_issue("created_date", idx, created_raw, "Invalid date")


def _validate_address(
    row: pd.Series, idx: int, schema: Dict[str, Dict[str, Any]], add_issue: Any
) -> None:
    if "address" not in row.index:
        return
    raw = row.get("address")
    if pd.isna(raw) or str(raw).strip() == "":
        add_issue("address", idx, raw, "Missing value")
        return
    value = str(raw).strip()
    min_len = int(schema.get("address", {}).get("min_length", 10))
    max_len = int(schema.get("address", {}).get("max_length", 200))
    if not (min_len <= len(value) <= max_len):
        add_issue(
            "address", idx, raw, f"Length must be between {min_len} and {max_len}"
        )


def _validate_income(
    row: pd.Series, idx: int, min_value: Any, max_value: Any, add_issue: Any
) -> None:
    if "income" not in row.index:
        return
    raw = row.get("income")
    value = pd.to_numeric(pd.Series([raw]), errors="coerce").iloc[0]
    if pd.isna(value):
        add_issue("income", idx, raw, "Income must be numeric")
        return
    if min_value is not None and value < min_value:
        add_issue("income", idx, raw, f"Income must be >= {min_value}")
    if max_value is not None and value > max_value:
        add_issue("income", idx, raw, f"Income must be <= {max_value}")


def _validate_account_status(
    row: pd.Series, idx: int, allowed_status: set[str], add_issue: Any
) -> None:
    if "account_status" not in row.index:
        return
    raw = row.get("account_status")
    if pd.isna(raw) or str(raw).strip() == "":
        add_issue("account_status", idx, raw, "Missing value")
        return
    value = str(raw).strip().lower()
    if allowed_status and value not in allowed_status:
        add_issue(
            "account_status", idx, raw, "Value not in configured account_status set"
        )
