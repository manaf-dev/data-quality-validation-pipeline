"""Report rendering for data quality profiling."""

from __future__ import annotations

from typing import Any, Dict, List


def build_data_quality_report(profile_results: Dict[str, Any], generated_at: str) -> str:
    """Build the Part 1 data quality report text."""
    if not profile_results:
        return "No profiling results available. Run profile() first."

    lines: List[str] = [
        "DATA QUALITY PROFILE REPORT",
        "===========================",
        "",
        f"Generated: {generated_at}",
        f"Total rows: {profile_results['row_count']}",
        f"Total columns: {profile_results['column_count']}",
        "",
        "COMPLETENESS:",
    ]

    for col in sorted(profile_results["completeness"].keys()):
        comp = profile_results["completeness"][col]
        lines.append(
            f"- {col}: {comp['completeness_pct']:.1f}% ({comp['missing_count']} missing)"
        )

    lines.extend(["", "DATA TYPES:"])
    for col in sorted(profile_results["data_types"].keys()):
        type_data = profile_results["data_types"][col]
        mark = "✓" if type_data["match"] else "X"
        if type_data["match"]:
            lines.append(f"- {col}: {type_data['actual'].upper()} {mark}")
        else:
            lines.append(
                f"- {col}: {type_data['actual'].upper()} {mark} (should be {type_data['expected'].upper()})"
            )

    lines.extend(["", "QUALITY ISSUES:"])
    issues = profile_results["issues"]
    if not issues:
        lines.append("1. No quality issues found.")
    else:
        for idx, issue in enumerate(issues, start=1):
            lines.append(f"{idx}. {issue['title']}: {issue['description']}")
            if issue.get("examples"):
                lines.append(f"   Examples: {issue['examples']}")
            lines.append(f"   Estimated impact: {issue['impact']}")

    severity = profile_results["severity"]
    lines.extend(
        [
            "",
            "SEVERITY:",
            f"- Critical (blocks processing): {severity.get('critical', 0)}",
            f"- High (data incorrect): {severity.get('high', 0)}",
            f"- Medium (needs cleaning): {severity.get('medium', 0)}",
        ]
    )
    return "\n".join(lines)

