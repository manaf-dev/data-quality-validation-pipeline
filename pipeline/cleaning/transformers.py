"""Data cleaning transformers and change tracking."""

from typing import Any, Dict, Tuple

import pandas as pd
from pandas.api.types import is_string_dtype

DATE_INPUT_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%d/%m/%Y"]


# Helpers
def _parse_series(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    valid = text.notna() & text.ne("") & ~text.str.lower().eq("invalid_date")
    pending = valid.copy()
    for fmt in DATE_INPUT_FORMATS:
        if not pending.any():
            break
        attempt = pd.to_datetime(text.where(pending), format=fmt, errors="coerce")
        matched = pending & attempt.notna()
        parsed.loc[matched] = attempt.loc[matched]
        pending = pending & parsed.isna()
    return parsed


def _coerce(value: Any, col_schema: Dict) -> Any:
    t = col_schema.get("type")
    if t == "float":
        n = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        return float(n) if pd.notna(n) else value
    if t == "int":
        n = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        return int(n) if pd.notna(n) else value
    return value


def _strip_whitespace(df: pd.DataFrame) -> int:
    changed = 0
    for col in df.columns:
        if not (is_string_dtype(df[col].dtype) or df[col].dtype == object):
            continue
        s = df[col].astype("string")
        trimmed = s.str.strip()
        blank = s.notna() & trimmed.eq("")
        diff = s.notna() & ~blank & trimmed.ne(s)
        df.loc[blank, col] = pd.NA
        df.loc[diff, col] = trimmed.loc[diff]
        changed += int((blank | diff).sum())
    return changed


def _normalize_phones(df: pd.DataFrame) -> int:
    if "phone" not in df.columns:
        return 0
    s = df["phone"].astype("string").str.strip()
    digits = s.str.replace(r"\D", "", regex=True)
    valid = s.notna() & digits.str.len().eq(10)
    norm = digits.str.replace(r"(\d{3})(\d{3})(\d{4})", r"\1-\2-\3", regex=True)
    changed = valid & norm.ne(s)
    df.loc[changed, "phone"] = norm.loc[changed]
    return int(changed.sum())


def _normalize_dates(df: pd.DataFrame, cleaning: Dict, schema: Dict) -> int:
    target = cleaning.get("date", {}).get("target_format", "%Y-%m-%d")
    date_cols = [
        c for c, r in schema.items() if r.get("type") == "date" and c in df.columns
    ]
    if not date_cols:
        date_cols = [c for c in ("date_of_birth", "created_date") if c in df.columns]
    changed = 0
    for col in date_cols:
        s = df[col].astype("string").str.strip()
        parsed = _parse_series(df[col])
        norm = parsed.dt.strftime(target)
        mask = parsed.notna() & norm.ne(s)
        df.loc[mask, col] = norm.loc[mask]
        changed += int(mask.sum())
    return changed


def _normalize_names(df: pd.DataFrame, cleaning: Dict) -> int:
    case = cleaning.get("name", {}).get("case", "title").lower()
    changed = 0
    for col in ("first_name", "last_name"):
        if col not in df.columns:
            continue
        s = df[col].astype("string").str.strip()
        valid = s.notna() & s.ne("")
        if case == "title":
            norm = s.str.title()
        elif case == "upper":
            norm = s.str.upper()
        elif case == "lower":
            norm = s.str.lower()
        else:
            norm = s.str.title()
        diff = valid & norm.ne(s)
        df.loc[diff, col] = norm.loc[diff]
        changed += int(diff.sum())
    return changed


def _normalize_emails(df: pd.DataFrame, cleaning: Dict) -> int:
    if "email" not in df.columns:
        return 0
    cfg = cleaning.get("email", {})
    s = df["email"].astype("string")
    norm = s.str.strip() if cfg.get("strip_whitespace", True) else s
    if cfg.get("lowercase", True):
        norm = norm.str.lower()
    norm = norm.mask(norm.eq(""), pd.NA)
    changed = norm.ne(s)
    df.loc[changed, "email"] = norm.loc[changed]
    return int(changed.sum())


def _handle_invalid_dates(
    df: pd.DataFrame, cleaning: Dict, schema: Dict
) -> Dict[str, Any]:
    imputation = cleaning.get("missing_values", {}).get("imputation", {})
    date_cols = [
        c for c, r in schema.items() if r.get("type") == "date" and c in df.columns
    ]
    actions: Dict[str, Any] = {}
    for col in date_cols:
        s = df[col].astype("string").str.strip()
        parsed = _parse_series(df[col])
        placeholder = str(imputation.get(col, "[UNKNOWN]")).strip().lower()
        is_missing_mask = s.isna() | s.eq("")
        is_placeholder = s.str.lower().eq(placeholder)
        invalid_mask = ~is_missing_mask & ~is_placeholder & parsed.isna()
        flag_col = f"{col}_invalid_flag"
        df[flag_col] = invalid_mask
        n_invalid = int(invalid_mask.sum())
        if n_invalid == 0:
            continue
        replacement = imputation.get(col, "[UNKNOWN]")
        df.loc[invalid_mask, col] = str(replacement)
        actions[col] = {
            "flag_column": flag_col,
            "invalid_rows": n_invalid,
            "replacement": replacement,
        }
    return actions


def _handle_missing_values(
    df: pd.DataFrame, cleaning: Dict, schema: Dict
) -> Dict[str, Any]:
    strategy = cleaning.get("missing_values", {}).get("strategy", "impute")
    imputation = cleaning.get("missing_values", {}).get("imputation", {})
    actions: Dict[str, Any] = {}
    if strategy != "impute":
        return actions
    for col, replacement in imputation.items():
        if col not in df.columns:
            continue
        mask = df[col].isna()
        n = int(mask.sum())
        if n == 0:
            continue
        coerced = _coerce(replacement, schema.get(col, {}))
        # Ensure type compatibility: convert column to object first if needed
        try:
            df[col] = df[col].astype(object)
            df.loc[mask, col] = coerced
        except Exception:
            df.loc[mask, col] = str(coerced)
        actions[col] = {"filled_rows": n, "replacement": coerced}
    return actions


def _normalize_allowed_values(
    df: pd.DataFrame, schema: Dict, cleaning: Dict
) -> Dict[str, Any]:
    imputation = cleaning.get("missing_values", {}).get("imputation", {})
    actions: Dict[str, Any] = {}
    for col, rules in schema.items():
        allowed_values = rules.get("allowed_values")
        if not allowed_values or col not in df.columns:
            continue
        allowed_set = {str(v).strip().lower() for v in allowed_values}
        series = df[col].astype("string").str.strip()
        invalid_mask = series.notna() & ~series.str.lower().isin(allowed_set)
        invalid_rows = int(invalid_mask.sum())
        if invalid_rows == 0:
            continue

        replacement = imputation.get(col)
        if replacement is None:
            replacement = allowed_values[0]
        df.loc[invalid_mask, col] = replacement
        actions[col] = {"normalized_rows": invalid_rows, "replacement": replacement}
    return actions


def _convert_types(df: pd.DataFrame, schema: Dict):
    converted = []
    for col, rules in schema.items():
        if col not in df.columns:
            continue
        t = rules.get("type")
        try:
            if t == "int":
                df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
                converted.append(col)
            elif t == "float":
                df[col] = pd.to_numeric(df[col], errors="coerce")
                converted.append(col)
        except Exception:
            pass
    return sorted(set(converted))


def clean_dataset(
    df: pd.DataFrame, config: Dict[str, Any]
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]
    schema = config.get("schema", {})
    cleaning = config.get("cleaning", {})
    stats: Dict[str, Any] = {}

    stats["whitespace_rows_affected"] = _strip_whitespace(out)
    stats["phone_rows_affected"] = _normalize_phones(out)
    stats["date_rows_affected"] = _normalize_dates(out, cleaning, schema)
    stats["name_rows_affected"] = _normalize_names(out, cleaning)
    stats["email_rows_affected"] = _normalize_emails(out, cleaning)
    stats["invalid_date_actions"] = _handle_invalid_dates(out, cleaning, schema)
    stats["invalid_categorical_actions"] = _normalize_allowed_values(out, schema, cleaning)
    stats["type_conversion_columns"] = _convert_types(out, schema)
    stats["missing_value_actions"] = _handle_missing_values(out, cleaning, schema)
    stats["rows_dropped_invalid_dates"] = 0  # strategy is flag+impute, not drop

    return out, stats
