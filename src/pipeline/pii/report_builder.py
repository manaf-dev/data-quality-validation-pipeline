"""Report builder for PII detection."""

from typing import Any, Dict, List

from src.pipeline.utils import get_timestamp


def build_pii_detection_report(results: Dict[str, Any]) -> str:
    """Render PII detection results in required report format."""
    if not results:
        return "No PII detection results available. Run detect() first."

    detected = results["detected_pii"]
    lines: List[str] = [
        "PII DETECTION REPORT",
        "======================",
        "",
        f"Generated: {get_timestamp()}",
        f"Total rows: {results['row_count']}",
        "",
        "RISK ASSESSMENT:",
        f"- HIGH: {', '.join(results['risk_assessment']['high'])}",
        f"- MEDIUM: {', '.join(results['risk_assessment']['medium'])}",
        "",
        "DETECTED PII:",
        f"- Emails found: {detected['emails_found']['count']} ({detected['emails_found']['pct']:.1f}%)",
        f"- Phone numbers found: {detected['phone_numbers_found']['count']} ({detected['phone_numbers_found']['pct']:.1f}%)",
        f"- Addresses found: {detected['addresses_found']['count']} ({detected['addresses_found']['pct']:.1f}%)",
        f"- Dates of birth found: {detected['dates_of_birth_found']['count']} ({detected['dates_of_birth_found']['pct']:.1f}%)",
        "",
        "EXPOSURE RISK:",
    ]

    for risk in results["exposure_risk"]:
        lines.append(f"- {risk}")

    lines.extend(
        [
            "",
            f"Rows with any exposed PII: {results['rows_with_any_pii']} ({results['rows_with_any_pii_pct']:.1f}%)",
        ]
    )

    if results.get("row_exposure_examples"):
        lines.append("Example exposed rows:")
        for row in results["row_exposure_examples"]:
            lines.append(f"- {row}")

    lines.extend(["", f"MITIGATION: {results['mitigation']}"])
    return "\n".join(lines)
