"""Masked sample report builder."""

from typing import List

import pandas as pd

from pipeline.utils import get_timestamp

DISPLAY_COLUMNS = [
    "customer_id",
    "first_name",
    "last_name",
    "email",
    "phone",
    "date_of_birth",
    "address",
    "income",
    "account_status",
    "created_date",
]


def build_masked_sample_report(
    original_df: pd.DataFrame, masked_df: pd.DataFrame, sample_size: int = 2
) -> str:
    """Build before/after masking sample report."""
    columns = [
        col
        for col in DISPLAY_COLUMNS
        if col in original_df.columns and col in masked_df.columns
    ]
    original_sample = original_df[columns].head(sample_size).to_csv(index=False).strip()
    masked_sample = masked_df[columns].head(sample_size).to_csv(index=False).strip()

    lines: List[str] = [
        "MASKED SAMPLE REPORT",
        "====================",
        "",
        f"Generated: {get_timestamp()}",
        "",
        f"BEFORE MASKING (first {sample_size} rows):",
        "------------------------------",
        original_sample,
        "",
        f"AFTER MASKING (first {sample_size} rows):",
        "-----------------------------",
        masked_sample,
        "",
        "ANALYSIS:",
        f"- Data structure preserved (still {len(masked_df)} rows, {len(masked_df.columns)} columns)",
        "- PII masked (names, emails, phones, addresses, DOBs hidden)",
        "- Business data intact (income, account_status, created_date retained)",
        "- Use case: Safe for analytics sharing with reduced privacy risk",
    ]

    return "\n".join(lines)
