"""PII detection helper functions"""

import re
from typing import Any, Dict, List

import pandas as pd

from src.pipeline.profiling.common import is_missing, parse_date


def run_pii_detection(
    df: pd.DataFrame,
    schema: Dict[str, Dict[str, Any]],
    pii_config: Dict[str, Any],
) -> Dict[str, Any]:
    """Run PII detection using schema and PII config rules."""
    normalized_df = df.copy()
    normalized_df.columns = [str(col).strip() for col in normalized_df.columns]
    row_count = len(normalized_df)

    email_pattern = schema.get("email", {}).get(
        "pattern", r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
    )
    email_regex = re.compile(email_pattern)
    phone_regex = re.compile(
        r"^(?:\d{3}-\d{3}-\d{4}|\(\d{3}\)\s*\d{3}-\d{4}|\d{3}\.\d{3}\.\d{4}|\d{10})$"
    )

    pii_columns = _get_detected_pii_columns(normalized_df, pii_config)
    counts = _build_detection_counts(normalized_df, row_count, email_regex, phone_regex)
    exposure = _build_exposure_view(normalized_df, pii_columns)

    rows_with_any_pii = int(exposure["has_any_pii"].sum())

    return {
        "row_count": row_count,
        "pii_columns_detected": pii_columns,
        "risk_assessment": _risk_assessment(),
        "detected_pii": counts,
        "exposure_risk": _exposure_risk(),
        "rows_with_any_pii": rows_with_any_pii,
        "rows_with_any_pii_pct": _pct(rows_with_any_pii, row_count),
        "row_exposure_examples": _row_exposure_examples(exposure, normalized_df),
        "mitigation": "Mask all PII before sharing with analytics teams",
    }


def _get_detected_pii_columns(
    df: pd.DataFrame, pii_config: Dict[str, Any]
) -> List[str]:
    configured = pii_config.get("pii_columns", [])
    return [col for col in configured if col in df.columns]


def _build_detection_counts(
    df: pd.DataFrame,
    row_count: int,
    email_regex: re.Pattern[str],
    phone_regex: re.Pattern[str],
) -> Dict[str, Dict[str, float]]:
    emails = _count_email_values(df, email_regex)
    phones = _count_phone_values(df, phone_regex)
    addresses = _count_non_missing(df, "address")
    dob_values = _count_valid_dates(df, "date_of_birth")

    return {
        "emails_found": {"count": emails, "pct": _pct(emails, row_count)},
        "phone_numbers_found": {
            "count": phones,
            "pct": _pct(phones, row_count),
        },
        "addresses_found": {
            "count": addresses,
            "pct": _pct(addresses, row_count),
        },
        "dates_of_birth_found": {
            "count": dob_values,
            "pct": _pct(dob_values, row_count),
        },
    }


def _count_email_values(df: pd.DataFrame, email_regex: re.Pattern[str]) -> int:
    if "email" not in df.columns:
        return 0
    series = df["email"].dropna().astype(str).str.strip()
    return int(series.apply(lambda value: email_regex.match(value) is not None).sum())


def _count_phone_values(df: pd.DataFrame, phone_regex: re.Pattern[str]) -> int:
    if "phone" not in df.columns:
        return 0
    series = df["phone"].dropna().astype(str).str.strip()
    return int(series.apply(lambda value: phone_regex.match(value) is not None).sum())


def _count_non_missing(df: pd.DataFrame, column: str) -> int:
    if column not in df.columns:
        return 0
    return int((~is_missing(df[column])).sum())


def _count_valid_dates(df: pd.DataFrame, column: str) -> int:
    if column not in df.columns:
        return 0
    series = df[column].dropna().astype(str).str.strip()
    return int(series.apply(lambda value: parse_date(value) is not None).sum())


def _build_exposure_view(df: pd.DataFrame, pii_columns: List[str]) -> pd.DataFrame:
    exposure = pd.DataFrame(index=df.index)
    exposure["has_name"] = _name_presence(df)
    exposure["has_email"] = _field_present(df, "email")
    exposure["has_phone"] = _field_present(df, "phone")
    exposure["has_address"] = _field_present(df, "address")
    exposure["has_date_of_birth"] = _field_present(df, "date_of_birth")
    exposure["has_any_pii"] = exposure.any(axis=1)
    exposure["pii_column_count"] = exposure.drop(columns=["has_any_pii"]).sum(axis=1)
    exposure["configured_pii_columns_detected"] = len(pii_columns)
    return exposure


def _name_presence(df: pd.DataFrame) -> pd.Series:
    return _field_present(df, "first_name") | _field_present(df, "last_name")


def _field_present(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series([False] * len(df), index=df.index)
    return ~is_missing(df[column])


def _risk_assessment() -> Dict[str, List[str]]:
    return {
        "high": [
            "Names (first_name, last_name)",
            "Emails",
            "Phone numbers",
            "Addresses",
            "Dates of birth",
        ],
        "medium": ["Income (financial sensitivity)"],
    }


def _exposure_risk() -> List[str]:
    return [
        "Phish customers (have emails)",
        "Spoof identities (have names + DOB + address)",
        "Social engineer (have phone numbers)",
    ]


def _row_exposure_examples(
    exposure_df: pd.DataFrame, source_df: pd.DataFrame
) -> List[str]:
    examples: List[str] = []
    exposed = exposure_df[exposure_df["has_any_pii"]].head(3)
    for row_idx in exposed.index:
        customer_id = (
            source_df.at[row_idx, "customer_id"]
            if "customer_id" in source_df.columns
            else row_idx
        )
        pii_count = int(exposure_df.at[row_idx, "pii_column_count"])
        examples.append(
            f"row={row_idx} customer_id={customer_id} pii_fields={pii_count}"
        )
    return examples


def _pct(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round((count / total) * 100, 1)
