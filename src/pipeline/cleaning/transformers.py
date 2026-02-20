"""Data cleaning transformers and change tracking."""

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
        "whitespace_rows_affected": _strip_whitespace(cleaned_df),
        "shifted_rows_repaired": _repair_shifted_rows(cleaned_df, schema),
        "phone_rows_affected": _normalize_phones(cleaned_df),
        "date_rows_affected": _normalize_dates(cleaned_df, cleaning_config, schema),
        "invalid_date_actions": {},
        "name_rows_affected": _normalize_names(cleaned_df, cleaning_config),
        "email_rows_affected": _normalize_emails(cleaned_df, cleaning_config),
        "rows_dropped_invalid_dates": 0,
        "type_conversion_columns": [],
        "missing_value_actions": {},
    }

    stats["invalid_date_actions"] = _handle_invalid_dates(
        cleaned_df, cleaning_config, schema
    )
    stats["missing_value_actions"] = _handle_missing_values(
        cleaned_df, cleaning_config, schema
    )
    stats["type_conversion_columns"] = _convert_types(cleaned_df, schema)
    return cleaned_df, stats


def _strip_whitespace(df: pd.DataFrame) -> int:
    """Strip leading/trailing whitespace in string-like columns and convert blanks to NA."""
    changed = 0
    candidate_columns = [
        col
        for col in df.columns
        if is_string_dtype(df[col].dtype) or df[col].dtype == object
    ]

    for column in candidate_columns:
        as_text = df[column].astype("string")
        trimmed = as_text.str.strip()
        non_null = as_text.notna()
        blank_mask = non_null & trimmed.eq("")
        trim_mask = non_null & ~blank_mask & trimmed.ne(as_text)

        df.loc[blank_mask, column] = pd.NA
        df.loc[trim_mask, column] = trimmed.loc[trim_mask]
        changed += int((blank_mask | trim_mask).sum())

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

    address_numeric = pd.to_numeric(df["address"], errors="coerce").notna()
    income_numeric = pd.to_numeric(df["income"], errors="coerce").notna()
    income_as_status = (
        df["income"].astype("string").str.strip().str.lower().isin(allowed_status)
    )
    status_looks_date = _parse_date_series(df["account_status"], DATE_INPUT_FORMATS).notna()
    created_missing = df["created_date"].isna()

    mask = (
        address_numeric
        & ~income_numeric
        & income_as_status
        & status_looks_date
        & created_missing
    )
    repaired = int(mask.sum())
    if repaired == 0:
        return 0

    original_address = df.loc[mask, "address"]
    original_income = df.loc[mask, "income"].astype("string").str.strip().str.lower()
    original_status = df.loc[mask, "account_status"].astype("string").str.strip()

    df.loc[mask, "income"] = original_address
    df.loc[mask, "account_status"] = original_income
    df.loc[mask, "created_date"] = original_status
    df.loc[mask, "address"] = pd.NA
    return repaired


def _normalize_phones(df: pd.DataFrame) -> int:
    """Normalize phone values to XXX-XXX-XXXX when possible."""
    if "phone" not in df.columns:
        return 0

    text = df["phone"].astype("string").str.strip()
    digits = text.str.replace(r"\D", "", regex=True)
    mask = text.notna() & text.ne("") & digits.str.len().eq(10)
    normalized = digits.str.replace(r"(\d{3})(\d{3})(\d{4})", r"\1-\2-\3", regex=True)
    change_mask = mask & normalized.ne(text)

    df.loc[change_mask, "phone"] = normalized.loc[change_mask]
    return int(change_mask.sum())


def _normalize_dates(
    df: pd.DataFrame, cleaning_config: Dict[str, Any], schema: Dict[str, Any]
) -> int:
    """Normalize configured date columns to target format if parsable."""
    target_format = cleaning_config.get("date", {}).get("target_format", "%Y-%m-%d")
    input_formats = cleaning_config.get("date", {}).get("input_formats", DATE_INPUT_FORMATS)

    date_columns = [
        col
        for col, col_schema in schema.items()
        if col_schema.get("type") == "date" and col in df.columns
    ]
    if not date_columns:
        date_columns = [col for col in ["date_of_birth", "created_date"] if col in df.columns]

    changed = 0
    for column in date_columns:
        source = df[column].astype("string").str.strip()
        parsed = _parse_date_series(df[column], input_formats)
        normalized = parsed.dt.strftime(target_format)
        change_mask = parsed.notna() & normalized.ne(source)

        df.loc[change_mask, column] = normalized.loc[change_mask]
        changed += int(change_mask.sum())

    return changed


def _handle_invalid_dates(
    df: pd.DataFrame, cleaning_config: Dict[str, Any], schema: Dict[str, Any]
) -> Dict[str, Dict[str, Any]]:
    """Flag and impute invalid date values for schema date columns."""
    date_config = cleaning_config.get("date", {})
    input_formats = date_config.get("input_formats", DATE_INPUT_FORMATS)
    imputation = cleaning_config.get("missing_values", {}).get("imputation", {})

    date_columns = [
        col
        for col, col_schema in schema.items()
        if col_schema.get("type") == "date" and col in df.columns
    ]
    if not date_columns:
        date_columns = [col for col in ["date_of_birth", "created_date"] if col in df.columns]

    actions: Dict[str, Dict[str, Any]] = {}
    for column in date_columns:
        source = df[column].astype("string").str.strip()
        parsed = _parse_date_series(df[column], input_formats)
        replacement = imputation.get(column, "[UNKNOWN]")
        placeholder = str(replacement).strip().lower()

        missing_mask = source.isna() | source.eq("")
        placeholder_mask = source.str.lower().eq(placeholder)
        invalid_mask = ~missing_mask & ~placeholder_mask & parsed.isna()

        flag_column = f"{column}_invalid_flag"
        df[flag_column] = invalid_mask
        invalid_rows = int(invalid_mask.sum())
        if invalid_rows == 0:
            continue

        compatible_replacement = _coerce_replacement(
            df[column], replacement, schema.get(column, {}), cleaning_config
        )
        df.loc[invalid_mask, column] = compatible_replacement
        actions[column] = {
            "flag_column": flag_column,
            "invalid_rows": invalid_rows,
            "replacement": compatible_replacement,
        }

    return actions


def _normalize_names(df: pd.DataFrame, cleaning_config: Dict[str, Any]) -> int:
    """Apply configured name case normalization."""
    name_case = str(cleaning_config.get("name", {}).get("case", "title")).lower()
    changed = 0

    for column in ["first_name", "last_name"]:
        if column not in df.columns:
            continue

        source = df[column].astype("string").str.strip()
        valid = source.notna() & source.ne("")

        if name_case == "title":
            normalized = source.str.title()
        elif name_case == "upper":
            normalized = source.str.upper()
        elif name_case == "lower":
            normalized = source.str.lower()
        else:
            normalized = source

        change_mask = valid & normalized.ne(source)
        df.loc[change_mask, column] = normalized.loc[change_mask]
        changed += int(change_mask.sum())

    return changed


def _normalize_emails(df: pd.DataFrame, cleaning_config: Dict[str, Any]) -> int:
    """Normalize email values by trimming and lowercasing when configured."""
    if "email" not in df.columns:
        return 0

    email_config = cleaning_config.get("email", {})
    lowercase = bool(email_config.get("lowercase", True))
    strip_whitespace = bool(email_config.get("strip_whitespace", True))

    source = df["email"].astype("string")
    normalized = source.str.strip() if strip_whitespace else source
    if lowercase:
        normalized = normalized.str.lower()

    normalized = normalized.mask(normalized.eq(""), pd.NA)
    change_mask = normalized.ne(source)

    df.loc[change_mask, "email"] = normalized.loc[change_mask]
    return int(change_mask.sum())


def _handle_missing_values(
    df: pd.DataFrame, cleaning_config: Dict[str, Any], schema: Dict[str, Any]
) -> Dict[str, Dict[str, Any]]:
    """Fill missing values using configured imputation strategy."""
    strategy = cleaning_config.get("missing_values", {}).get("strategy", "impute")
    imputation = cleaning_config.get("missing_values", {}).get("imputation", {})
    actions: Dict[str, Dict[str, Any]] = {}

    if strategy != "impute":
        return actions

    for column, replacement in imputation.items():
        if column not in df.columns:
            continue

        mask = df[column].isna()
        filled_rows = int(mask.sum())
        if filled_rows == 0:
            continue

        compatible_replacement = _coerce_replacement(
            df[column], replacement, schema.get(column, {}), cleaning_config
        )
        df.loc[mask, column] = compatible_replacement
        actions[column] = {
            "filled_rows": filled_rows,
            "replacement": compatible_replacement,
        }

    return actions


def _coerce_replacement(
    series: pd.Series,
    replacement: Any,
    column_schema: Dict[str, Any],
    cleaning_config: Dict[str, Any],
) -> Any:
    """Coerce replacement value to one compatible with target column schema/dtype."""
    expected_type = column_schema.get("type") if isinstance(column_schema, dict) else None

    if replacement is None:
        return None

    if expected_type == "date":
        date_config = cleaning_config.get("date", {})
        target_format = date_config.get("target_format", "%Y-%m-%d")
        input_formats = date_config.get("input_formats", DATE_INPUT_FORMATS)

        if isinstance(replacement, datetime):
            return replacement.strftime(target_format)

        text = str(replacement).strip()
        parsed = _parse_date(text, input_formats)
        return parsed.strftime(target_format) if parsed else text

    if expected_type == "int":
        numeric = pd.to_numeric(pd.Series([replacement]), errors="coerce").iloc[0]
        if pd.notna(numeric):
            return int(numeric)

    if expected_type == "float":
        numeric = pd.to_numeric(pd.Series([replacement]), errors="coerce").iloc[0]
        if pd.notna(numeric):
            return float(numeric)

    if is_string_dtype(series.dtype):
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
                numeric = pd.to_numeric(df[column], errors="coerce")
                if numeric.notna().any():
                    df[column] = numeric.astype("Int64")
                    converted_columns.append(column)
            elif expected_type == "float":
                df[column] = pd.to_numeric(df[column], errors="coerce")
                converted_columns.append(column)
        except (ValueError, TypeError):
            continue

    return sorted(set(converted_columns))


def _parse_date_series(series: pd.Series, input_formats: list[str]) -> pd.Series:
    """Parse a text series to datetime using multiple explicit formats."""
    text = series.astype("string").str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    valid = text.notna() & text.ne("") & ~text.str.lower().eq("invalid_date")
    pending = valid.copy()

    for fmt in input_formats:
        if not pending.any():
            break
        attempt = pd.to_datetime(text.where(pending), format=fmt, errors="coerce")
        matched = pending & attempt.notna()
        parsed.loc[matched] = attempt.loc[matched]
        pending = pending & parsed.isna()

    return parsed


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
