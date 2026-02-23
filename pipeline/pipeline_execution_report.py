"""Pipeline execution report rendering."""

from typing import Any, Dict, List


def build_pipeline_execution_report(
    timestamp: str,
    stages_results: List[Dict[str, Any]],
    summary: Dict[str, Any],
) -> str:
    """Build the end-to-end pipeline execution report text."""
    lines: List[str] = [
        "PIPELINE EXECUTION REPORT",
        "=========================",
        f"Timestamp: {timestamp}",
        "",
    ]

    for index, stage in enumerate(stages_results, start=1):
        lines.append(f"Stage {index}: {stage['name']}")
        marker = "✓" if stage.get("success", False) else "✗"
        lines.append(f"{marker} {stage.get('headline', '')}".rstrip())
        for detail in stage.get("details", []):
            lines.append(f"- {detail}")
        lines.append("")

    lines.extend(
        [
            "SUMMARY:",
            f"- Input: {summary.get('input_rows', 0)} rows (messy)",
            f"- Output: {summary.get('output_rows', 0)} rows (clean, masked, validated)",
            f"- Quality: {summary.get('quality', 'UNKNOWN')}",
            f"- PII Risk: {summary.get('pii_risk', 'UNKNOWN')}",
            f"Status: {summary.get('status', 'UNKNOWN')}",
        ]
    )
    return "\n".join(lines)
