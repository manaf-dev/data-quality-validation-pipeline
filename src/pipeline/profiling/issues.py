"""Issue compilation and severity summarization."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from src.pipeline.profiling.common import is_missing


def compile_issues(profile_results: Dict[str, Any], df: pd.DataFrame) -> List[Dict[str, Any]]:
    """Convert profiling metrics into issue records for reporting."""
    issues: List[Dict[str, Any]] = []
    row_count = max(len(df), 1)

    for col, comp in profile_results["completeness"].items():
        missing_count = comp["missing_count"]
        if missing_count <= 0:
            continue
        missing_pct = (missing_count / row_count) * 100
        issues.append(
            {
                "severity": "high" if missing_pct >= 20 else "medium",
                "title": f"Missing values in {col}",
                "description": f"{missing_count} rows missing {col}",
                "impact": f"{missing_count} rows have missing {col} = {missing_pct:.1f}% incomplete",
                "examples": _build_examples(df, col, is_missing(df[col])),
            }
        )

    for col, type_data in profile_results["data_types"].items():
        if type_data["match"]:
            continue
        issues.append(
            {
                "severity": "medium" if type_data["expected"] == "date" else "high",
                "title": f"Data type mismatch in {col}",
                "description": f"Detected {type_data['actual']}, expected {type_data['expected']}",
                "impact": f"All rows in {col} may require conversion/normalization",
                "examples": _build_examples(
                    df, col, pd.Series([True] * len(df), index=df.index)
                ),
            }
        )

    for col, formats in profile_results["format_issues"].items():
        if len(formats) <= 1:
            continue
        formatted = ", ".join(
            [f"{fmt} ({meta['count']})" for fmt, meta in sorted(formats.items())]
        )
        issues.append(
            {
                "severity": "medium",
                "title": f"Multiple formats in {col}",
                "description": f"Formats found: {formatted}",
                "impact": f"{col} requires normalization before downstream use",
                "examples": _format_examples_for_formats(formats),
            }
        )

    customer_id_uniqueness = profile_results["uniqueness"].get("customer_id")
    if customer_id_uniqueness and customer_id_uniqueness["violation"]:
        issues.append(
            {
                "severity": "critical",
                "title": "customer_id uniqueness violation",
                "description": f"{customer_id_uniqueness['duplicates']} duplicate customer_id values",
                "impact": "Duplicate primary identifiers can break joins and overwrite records",
                "examples": [f"duplicate_values={customer_id_uniqueness['examples']}"],
            }
        )

    for col, invalids in profile_results["invalid_values"].items():
        if not invalids:
            continue
        invalid_count = len(invalids)
        issues.append(
            {
                "severity": "critical" if col == "customer_id" else "high",
                "title": f"Invalid values in {col}",
                "description": f"Detected {invalid_count}+ invalid values in {col}",
                "impact": f"At least {invalid_count} rows fail business rules for {col}",
                "examples": [
                    f"row={x['row']} customer_id={x['customer_id']} value={x['value']} reason={x['reason']}"
                    for x in invalids[:3]
                ],
            }
        )

    account_status = profile_results["categorical_validity"].get("account_status")
    if account_status and not account_status["valid"]:
        issues.append(
            {
                "severity": "high",
                "title": "Invalid account_status categories",
                "description": f"Unexpected values: {account_status['unexpected']}",
                "impact": "Rows with invalid account_status may be excluded from business logic",
                "examples": [f"unexpected={account_status['unexpected']}"]
                if account_status["unexpected"]
                else [],
            }
        )

    return issues


def categorize_severity(issues: List[Dict[str, Any]]) -> Dict[str, int]:
    """Count issues by severity level."""
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for issue in issues:
        level = issue.get("severity", "low")
        counts[level] = counts.get(level, 0) + 1
    return counts


def _build_examples(df: pd.DataFrame, col: str, mask: pd.Series) -> List[str]:
    examples: List[str] = []
    cols = [col] + (["customer_id"] if "customer_id" in df.columns else [])
    candidates = df.loc[mask, cols].head(3)
    for idx, row in candidates.iterrows():
        customer_id = row.get("customer_id", idx)
        examples.append(f"row={idx} customer_id={customer_id} value={row.get(col)}")
    return examples


def _format_examples_for_formats(formats: Dict[str, Dict[str, Any]]) -> List[str]:
    examples: List[str] = []
    for fmt, meta in sorted(formats.items()):
        if not meta["examples"]:
            continue
        examples.append(f"{fmt}: {meta['examples'][0]}")
        if len(examples) >= 3:
            break
    return examples

