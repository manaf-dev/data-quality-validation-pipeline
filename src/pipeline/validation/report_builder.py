"""Validation report builder."""

from typing import Any, Dict, List

from src.pipeline.utils import get_timestamp


def build_validation_report(results: Dict[str, Any]) -> str:
    """Build human-readable validation report."""
    if not results:
        return "No validation results available. Run validate() first."

    lines: List[str] = [
        "VALIDATION RESULTS",
        "==================",
        "",
        f"Generated: {get_timestamp()}",
        f"Total rows: {results['row_count']}",
        f"PASS: {results['passed_rows']} rows passed all checks",
        f"FAIL: {results['failed_rows']} rows failed",
        "",
        "FAILURES BY COLUMN:",
        "-------------------",
    ]

    failures_by_column = results.get("failures_by_column", {})
    if not failures_by_column:
        lines.append("No failures detected.")
        return "\n".join(lines)

    for column in sorted(failures_by_column.keys()):
        lines.append(f"{column}:")
        for failure in failures_by_column[column]:
            row_number = failure["row_number"]
            value = failure["value"]
            message = failure["message"]
            lines.append(f"- Row {row_number}: '{value}' ({message})")
        lines.append("")

    return "\n".join(lines).rstrip()
