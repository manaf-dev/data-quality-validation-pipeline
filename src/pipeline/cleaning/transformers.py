"""Data cleaning transformers and change tracking."""

import re
from datetime import datetime
from typing import Any, Dict, Tuple

import pandas as pd
from pandas.api.types import is_string_dtype

DATE_INPUT_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%d/%m/%Y"]


def clean_dataset(df: pd.DataFrame, config) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Perform comprehensive data cleaning."""

    cleaned_df = df.copy()
    cleaned_df.columns = [str(col).strip() for col in cleaned_df.columns]

    cleaning_config = config.get("cleaning", {})
    schema = config.get("schema", {})
    stats = {
        "whitespace_rows_affected": 0,
        "shifted_rows_repaired": 0,
        "phone_rows_affected": 0,
        "date_rows_affected": 0,
        "name_rows_affected": 0,
        "email_rows_affected": 0,
        "rows_dropped_invalid_dates": 0,
        "type_conversion_columns": [],
        "missing_value_actions": {},
    }

    stats["whitespace_rows_affected"] = _strip_whitespace(cleaned_df)
    stats["shifted_rows_repaired"] = _repair_shifted_rows(cleaned_df, schema)
    stats["phone_rows_affected"] = _normalize_phones(cleaned_df)
    stats["date_rows_affected"] = _normalize_dates(cleaned_df, cleaning_config)
    stats["name_rows_affected"] = _normalize_names(cleaned_df, cleaning_config)
    stats["email_rows_affected"] = _normalize_emails(cleaned_df, cleaning_config)
    cleaned_df, stats["rows_dropped_invalid_dates"] = _drop_invalid_required_date_rows(
        cleaned_df
    )
    stats["missing_value_actions"] = _handle_missing_values(
        cleaned_df, cleaning_config, schema
    )
    stats["type_conversion_columns"] = _convert_types(cleaned_df, schema)

    return cleaned_df, stats


def _strip_whitespace(df: pd.DataFrame) -> int:
    """Strip leading/trailing whitespace in string-like columns and convert blanks to NA."""
    changed = 0
    for column in df.columns:
        if not is_string_dtype(df[column].dtype) and df[column].dtype != object:
            continue

        for idx, value in df[column].items():
            if pd.isna(value):
                continue
            original = str(value)
            trimmed = original.strip()

            if trimmed == "":
                if pd.notna(df.at[idx, column]):
                    df.at[idx, column] = pd.NA
                    changed += 1
                continue

            if trimmed != original:
                df.at[idx, column] = trimmed
                changed += 1
    return changed


def _repair_shifted_rows(df: pd.DataFrame, schema: Dict[str, Any]) -> int:
    """Repair rows shifted by missing address using deterministic heuristic."""
    required = {"address", "income", "account_status", "created_date"}
    if not required.issubset(df.columns):
        return 0

    allowed_status = {
        str(value).strip().lower()
        for value in schema.get("account_status", {}).get(
            "allowed_values", ["active", "inactive", "suspended"]
        )
    }
    repaired = 0

    for idx, row in df.iterrows():
        address = row["address"]
        income = row["income"]
        status = row["account_status"]
        created = row["created_date"]

        address_numeric = _to_float(address) is not None
        income_not_numeric = _to_float(income) is None
        status_looks_date = _parse_date(str(status), DATE_INPUT_FORMATS) is not None
        created_missing = pd.isna(created)
        income_is_status = str(income).strip().lower() in allowed_status

        if (
            address_numeric
            and income_not_numeric
            and status_looks_date
            and created_missing
            and income_is_status
        ):
            df.at[idx, "income"] = address
            df.at[idx, "account_status"] = str(income).strip().lower()
            df.at[idx, "created_date"] = status
            df.at[idx, "address"] = pd.NA
            repaired += 1

    return repaired


def _normalize_phones(df: pd.DataFrame) -> int:
    """Normalize phone values to XXX-XXX-XXXX when possible."""
    if "phone" not in df.columns:
        return 0

    changed = 0
    for idx, value in df["phone"].items():
        if pd.isna(value) or str(value).strip() == "":
            continue

        original = str(value).strip()
        digits = re.sub(r"\D", "", original)
        if len(digits) != 10:
            continue

        normalized = f"{digits[0:3]}-{digits[3:6]}-{digits[6:10]}"
        if normalized != original:
            df.at[idx, "phone"] = normalized
            changed += 1

    return changed


def _normalize_dates(df: pd.DataFrame, cleaning_config: Dict[str, Any]) -> int:
    """Normalize configured date columns to YYYY-MM-DD if parsable."""
    changed = 0
    target_format = cleaning_config.get("date", {}).get("target_format", "%Y-%m-%d")
    input_formats = cleaning_config.get("date", {}).get(
        "input_formats", DATE_INPUT_FORMATS
    )

    for column in ["date_of_birth", "created_date"]:
        if column not in df.columns:
            continue

        for idx, value in df[column].items():
            if pd.isna(value) or str(value).strip() == "":
                continue

            original = str(value).strip()
            parsed = _parse_date(original, input_formats)
            if parsed is None:
                continue

            normalized = parsed.strftime(target_format)
            if normalized != original:
                df.at[idx, column] = normalized
                changed += 1

    return changed


def _normalize_names(df: pd.DataFrame, cleaning_config: Dict[str, Any]) -> int:
    """Apply configured name case normalization."""
    changed = 0
    name_case = str(cleaning_config.get("name", {}).get("case", "title")).lower()

    for column in ["first_name", "last_name"]:
        if column not in df.columns:
            continue

        for idx, value in df[column].items():
            if pd.isna(value) or str(value).strip() == "":
                continue

            original = str(value).strip()
            if name_case == "title":
                normalized = original.title()
            elif name_case == "upper":
                normalized = original.upper()
            elif name_case == "lower":
                normalized = original.lower()
            else:
                normalized = original

            if normalized != original:
                df.at[idx, column] = normalized
                changed += 1

    return changed


def _normalize_emails(df: pd.DataFrame, cleaning_config: Dict[str, Any]) -> int:
    """Normalize email values by trimming and lowercasing when configured."""
    if "email" not in df.columns:
        return 0

    email_config = cleaning_config.get("email", {})
    lowercase = bool(email_config.get("lowercase", True))
    strip_whitespace = bool(email_config.get("strip_whitespace", True))
    changed = 0

    for idx, value in df["email"].items():
        if pd.isna(value):
            continue

        original = str(value)
        normalized = original.strip() if strip_whitespace else original
        if lowercase:
            normalized = normalized.lower()

        if normalized == "":
            normalized = pd.NA

        if normalized != original:
            df.at[idx, "email"] = normalized
            changed += 1

    return changed


def _handle_missing_values(
    df: pd.DataFrame, cleaning_config: Dict[str, Any], schema: Dict[str, Any]
) -> Dict[str, Dict[str, Any]]:
    """Fill missing values using configured imputation strategy."""
    strategy = cleaning_config.get("missing_values", {}).get("strategy", "impute")
    imputation = cleaning_config.get("missing_values", {}).get("imputation", {})
    actions = {}

    if strategy != "impute":
        return actions

    for column in df.columns:
        if column not in imputation:
            continue

        if column not in df.columns:
            continue

        replacement = imputation[column]
        mask = df[column].isna()
        count = int(mask.sum())
        if count == 0:
            continue

        compatible_replacement = _coerce_replacement(df[column], replacement)
        df.loc[mask, column] = compatible_replacement
        actions[column] = {
            "filled_rows": count,
            "replacement": compatible_replacement,
        }
    return actions


def _coerce_replacement(series: pd.Series, replacement: Any) -> Any:
    """Coerce replacement value to one compatible with target column dtype."""
    if is_string_dtype(series.dtype) and replacement is not None:
        return str(replacement)
    return replacement


def _convert_types(df: pd.DataFrame, schema: Dict[str, Any]) -> list[str]:
    """Convert numeric columns to schema-compatible dtypes where possible."""
    converted_columns: list[str] = []
    for column, col_schema in schema.items():
        if column not in df.columns:
            continue

        expected_type = col_schema.get("type")
        try:
            if expected_type == "int":
                df[column] = pd.to_numeric(df[column], errors="coerce")
                if df[column].notna().any():
                    df[column] = df[column].astype("Int64")
                    converted_columns.append(column)
            elif expected_type == "float":
                df[column] = pd.to_numeric(df[column], errors="coerce")
                converted_columns.append(column)
        except (ValueError, TypeError):
            continue
    return sorted(set(converted_columns))


def _to_float(value: Any) -> float | None:
    """Convert value to float when possible."""
    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
    if pd.isna(numeric):
        return None
    return float(numeric)


def _drop_invalid_required_date_rows(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Drop rows with unparseable required date fields after normalization."""
    required_date_columns = [column for column in ["date_of_birth", "created_date"] if column in df.columns]
    if not required_date_columns:
        return df, 0

    drop_mask = pd.Series([False] * len(df), index=df.index)
    for column in required_date_columns:
        invalid_col_mask = pd.Series([False] * len(df), index=df.index)
        for idx, value in df[column].items():
            if pd.isna(value) or str(value).strip() == "":
                invalid_col_mask.at[idx] = True
                continue
            if _parse_date(str(value), DATE_INPUT_FORMATS) is None:
                invalid_col_mask.at[idx] = True
        drop_mask = drop_mask | invalid_col_mask

    dropped = int(drop_mask.sum())
    if dropped == 0:
        return df, 0

    cleaned_df = df.loc[~drop_mask].copy()
    cleaned_df.reset_index(drop=True, inplace=True)
    return cleaned_df, dropped


def _parse_date(value: str, input_formats: list[str]) -> datetime | None:
    """Parse a date value using configured input formats."""
    text = value.strip()
    if text.lower() == "invalid_date":
        return None

    for fmt in input_formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue

    return None
