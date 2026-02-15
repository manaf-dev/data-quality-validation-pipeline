"""PII masking transformers."""

import re
from typing import Any, Dict

import pandas as pd


def mask_dataset(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """Apply masking to configured PII fields while preserving structure."""
    masked_df = df.copy()
    masked_df.columns = [str(col).strip() for col in masked_df.columns]

    masking_cfg = config.get("masking", {})
    for column, strategy_cfg in masking_cfg.items():
        if column not in masked_df.columns:
            continue
        masked_df[column] = masked_df[column].apply(
            lambda value: apply_mask_strategy(value, strategy_cfg)
        )

    return masked_df


def apply_mask_strategy(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Apply one configured masking strategy to a value."""
    if pd.isna(value):
        return value

    strategy = strategy_cfg.get("strategy", "")
    strategy_handlers = {
        "partial_redact": mask_partial_redact,
        "partial_email": mask_partial_email,
        "mask_all_but_last": mask_all_but_last,
        "full_redact": mask_full_redact,
        "partial_date": mask_partial_date,
    }
    handler = strategy_handlers.get(strategy)
    if handler is None:
        return value
    return handler(value, strategy_cfg)


def mask_partial_redact(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Mask text as prefix + stars according to preserve_first."""
    text = str(value).strip()
    if text == "":
        return text

    preserve_first = int(strategy_cfg.get("preserve_first", 1))
    prefix = text[:preserve_first]
    return f"{prefix}{'*' * max(3, len(text) - preserve_first)}"


def mask_partial_email(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Mask email local-part while optionally preserving domain."""
    text = str(value).strip()
    if text == "" or "@" not in text:
        return text

    local, domain = text.split("@", 1)
    preserve_first = int(strategy_cfg.get("preserve_first", 1))
    preserve_domain = bool(strategy_cfg.get("preserve_domain", True))
    preserved_local = local[:preserve_first].lower() if local else ""
    masked_local = f"{preserved_local}{'*' * max(3, len(local) - preserve_first)}"
    output_domain = domain.lower() if preserve_domain else "masked.local"
    return f"{masked_local}@{output_domain}"


def mask_all_but_last(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Mask all digits except configured trailing digits."""
    text = str(value).strip()
    if text == "":
        return text

    digits = re.sub(r"\D", "", text)
    preserve_last = int(strategy_cfg.get("preserve_last", 4))
    if len(digits) < preserve_last:
        return "***-***-****"
    return f"***-***-{digits[-preserve_last:]}"


def mask_full_redact(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Replace non-empty value with configured replacement token."""
    text = str(value).strip()
    if text == "":
        return text

    replacement = strategy_cfg.get("replacement", "[MASKED ADDRESS]")
    return replacement


def mask_partial_date(value: Any, strategy_cfg: Dict[str, Any]) -> Any:
    """Mask date-like text with configurable year/month/day preservation."""
    text = str(value).strip()
    if text == "":
        return text

    preserve_year = bool(strategy_cfg.get("preserve_year", True))
    mask_month = bool(strategy_cfg.get("mask_month", True))
    mask_day = bool(strategy_cfg.get("mask_day", True))

    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        year = text[:4] if preserve_year else "****"
        month = "**" if mask_month else text[5:7]
        day = "**" if mask_day else text[8:10]
        return f"{year}-{month}-{day}"

    return "****-**-**"
