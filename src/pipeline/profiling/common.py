"""Shared helpers for profiling analyzers."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Dict

import pandas as pd


def is_missing(series: pd.Series) -> pd.Series:
    """Treat null and whitespace-only values as missing."""
    stripped_empty = series.astype(str).str.strip().eq("")
    return series.isna() | stripped_empty


def normalize_pandas_dtype(dtype: str) -> str:
    """Map pandas dtype string to a simplified schema type."""
    lowered = dtype.lower()
    if "int" in lowered:
        return "int"
    if "float" in lowered:
        return "float"
    if "datetime" in lowered:
        return "date"
    if "bool" in lowered:
        return "bool"
    return "string"


def detect_phone_format(value: str) -> str:
    """Return coarse phone format buckets used for profiling."""
    if re.match(r"^\d{3}-\d{3}-\d{4}$", value):
        return "XXX-XXX-XXXX"
    if re.match(r"^\(\d{3}\)\s*\d{3}-\d{4}$", value):
        return "(XXX) XXX-XXXX"
    if re.match(r"^\d{3}\.\d{3}\.\d{4}$", value):
        return "XXX.XXX.XXXX"
    if re.match(r"^\d{10}$", value):
        return "XXXXXXXXXX"
    return "OTHER"


def detect_date_format(value: str) -> str:
    """Return date format buckets used for profiling."""
    if value.lower() == "invalid_date":
        return "INVALID"
    if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        return "YYYY-MM-DD"
    if re.match(r"^\d{4}/\d{2}/\d{2}$", value):
        return "YYYY/MM/DD"
    if re.match(r"^\d{2}/\d{2}/\d{4}$", value):
        return "MM/DD/YYYY"
    if re.match(r"^\d{2}-\d{2}-\d{4}$", value):
        return "DD-MM-YYYY"
    return "OTHER"


def parse_date(value: Any) -> datetime | None:
    """Parse supported date inputs; return None for invalid values."""
    if pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text.lower() == "invalid_date":
        return None
    for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%d/%m/%Y"]:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def calculate_age(dob: datetime) -> int:
    """Calculate age in full years."""
    today = datetime.now()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def schema_expected_type(schema: Dict[str, Dict[str, Any]], column: str) -> str:
    """Read expected type from schema."""
    return str(schema.get(column, {}).get("type", "unknown"))

