"""Cleaning log report builder."""

from typing import Any, Dict

from pipeline.utils import get_timestamp


def build_cleaning_log(
    cleaning_stats: Dict[str, Any],
    pre_validation: Dict[str, Any],
    post_validation: Dict[str, Any],
    output_rows: int,
    output_cols: int,
) -> str:
    """Build a human-readable cleaning log report."""
    lines = [
        "DATA CLEANING LOG",
        "=================",
        "",
        f"Generated: {get_timestamp()}",
        "",
        "ACTIONS TAKEN:",
        "--------------",
        "Normalization:",
        f"- Phone format: Converted mixed formats → XXX-XXX-XXXX ({cleaning_stats.get('phone_rows_affected', 0)} rows affected)",
        f"- Date format: Converted mixed formats → YYYY-MM-DD ({cleaning_stats.get('date_rows_affected', 0)} rows affected)",
        f"- Name case: Applied title case ({cleaning_stats.get('name_rows_affected', 0)} rows affected)",
        f"- Email case/whitespace: Normalised ({cleaning_stats.get('email_rows_affected', 0)} rows affected)",
        f"- Invalid date rows flagged: {sum(v.get('invalid_rows', 0) for v in cleaning_stats.get('invalid_date_actions', {}).values())}",
        "",
        "Missing Values:",
    ]
    mv = cleaning_stats.get("missing_value_actions", {})
    if not mv:
        lines.append("- No missing value imputations required")
    else:
        for col in sorted(mv):
            a = mv[col]
            lines.append(
                f"- {col}: {a['filled_rows']} rows filled → '{a['replacement']}'"
            )

    pre_fail = pre_validation.get("failed_rows", 0)
    post_fail = post_validation.get("failed_rows", 0)
    lines += [
        "",
        "Validation After Cleaning:",
        f"- Before: {pre_fail} rows failed",
        f"- After:  {post_fail} rows failed",
        f"- Status: {'PASS ✓' if post_fail == 0 else 'FAIL ✗ (see validation_results_cleaned.txt)'}",
        "",
        f"Output: customers_cleaned.csv ({output_rows} rows, {output_cols} columns)",
    ]

    return "\n".join(lines)
