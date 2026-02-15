"""Cleaning log report builder."""

from typing import Any, Dict, List

from src.pipeline.utils import get_timestamp


def build_cleaning_log(
    cleaning_stats: Dict[str, Any],
    pre_validation: Dict[str, Any],
    post_validation: Dict[str, Any],
    output_rows: int,
    output_cols: int,
) -> str:
    """Build a human-readable cleaning log report."""
    lines: List[str] = [
        "DATA CLEANING LOG",
        "=================",
        "",
        f"Generated: {get_timestamp()}",
        "",
        "ACTIONS TAKEN:",
        "--------------",
        "Normalization:",
        (
            "- Phone format: Converted mixed formats -> XXX-XXX-XXXX "
            f"({cleaning_stats.get('phone_rows_affected', 0)} rows affected)"
        ),
        (
            "- Date format: Converted mixed formats -> YYYY-MM-DD "
            f"({cleaning_stats.get('date_rows_affected', 0)} rows affected)"
        ),
        (
            "- Name case: Applied configured case normalization "
            f"({cleaning_stats.get('name_rows_affected', 0)} rows affected)"
        ),
        (
            "- Invalid date rows dropped: "
            f"{cleaning_stats.get('rows_dropped_invalid_dates', 0)}"
        ),
        "",
        "Missing Values:",
    ]

    missing_actions = cleaning_stats.get("missing_value_actions", {})
    if not missing_actions:
        lines.append("- No missing value imputations applied")
    else:
        for column in sorted(missing_actions.keys()):
            action = missing_actions[column]
            lines.append(
                f"- {column}: {action['filled_rows']} rows filled -> '{action['replacement']}'"
            )

    lines.extend(
        [
            "",
            "Validation After Cleaning:",
            f"- Before: {pre_validation.get('failed_rows', 0)} rows failed",
            f"- After: {post_validation.get('failed_rows', 0)} rows failed",
            (
                "- Status: PASS"
                if post_validation.get("failed_rows", 0) == 0
                else "- Status: FAIL"
            ),
            "",
            f"Output: customers_cleaned.csv ({output_rows} rows, {output_cols} columns)",
        ]
    )

    return "\n".join(lines)
