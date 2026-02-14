"""Data quality profiling module.

This module analyzes raw data to identify quality issues including:
- Completeness (missing values)
- Data type correctness
- Format inconsistencies
- Invalid values
- Uniqueness violations
- Categorical validity
"""

import logging
import re
from typing import Any, Dict, List

import pandas as pd

from .utils import Config, get_timestamp

logger = logging.getLogger("pii_pipeline.profiler")


class DataProfiler:
    """Profile data quality and generate comprehensive quality reports.

    Analyzes datasets to identify completeness issues, data type mismatches,
    format inconsistencies, and other quality problems.
    """

    def __init__(self, config: Config):
        """Initialize the data profiler.

        Args:
            config: Pipeline configuration object
        """
        self.config = config
        self.schema = config.get_schema()
        self.profile_results = {}

    def profile(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Perform comprehensive data quality profiling.

        Args:
            df: DataFrame to profile

        Returns:
            Dictionary containing profiling results with keys:
                - completeness: Missing value percentages
                - data_types: Detected vs expected data types
                - issues: List of identified quality issues
                - severity: Issue counts by severity level
        """
        logger.info("Starting data quality profiling...")

        self.profile_results = {
            "row_count": len(df),
            "column_count": len(df.columns),
            "completeness": self._analyze_completeness(df),
            "data_types": self._analyze_data_types(df),
            "format_issues": self._analyze_format_issues(df),
            "uniqueness": self._analyze_uniqueness(df),
            "invalid_values": self._analyze_invalid_values(df),
            "categorical_validity": self._analyze_categorical_validity(df),
            "issues": [],
        }

        # Compile all issues
        self._compile_issues(df)

        # Categorize by severity
        self.profile_results["severity"] = self._categorize_severity()

        logger.info(
            f"Profiling complete. Found {len(self.profile_results['issues'])} issues."
        )

        return self.profile_results

    def _analyze_completeness(self, df: pd.DataFrame) -> Dict[str, float]:
        """Analyze completeness (non-missing) percentage for each column.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary mapping column names to completeness percentages
        """
        completeness = {}
        total = len(df)

        for col in df.columns:
            # Count non-null values
            non_null = df[col].notna().sum()
            completeness[col] = (non_null / total * 100) if total > 0 else 0.0

        logger.debug(f"Completeness analysis: {completeness}")
        return completeness

    def _analyze_data_types(self, df: pd.DataFrame) -> Dict[str, Dict[str, str]]:
        """Analyze actual vs expected data types.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary with actual and expected types for each column
        """
        type_analysis = {}

        for col in df.columns:
            actual_type = str(df[col].dtype)
            expected_type = self.schema.get(col, {}).get("type", "unknown")

            # Normalize pandas dtype to schema type
            if "int" in actual_type:
                normalized_actual = "int"
            elif "float" in actual_type:
                normalized_actual = "float"
            elif "object" in actual_type:
                normalized_actual = "string"
            elif "datetime" in actual_type:
                normalized_actual = "date"
            else:
                normalized_actual = actual_type

            type_analysis[col] = {
                "actual": normalized_actual,
                "expected": expected_type,
                "match": normalized_actual == expected_type,
            }

        logger.debug(f"Data type analysis complete for {len(type_analysis)} columns")
        return type_analysis

    def _analyze_format_issues(self, df: pd.DataFrame) -> Dict[str, List[str]]:
        """Identify format inconsistencies in string columns.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary mapping column names to lists of detected formats
        """
        format_issues = {}

        # Analyze phone formats
        if "phone" in df.columns:
            phone_formats = (
                df["phone"].dropna().apply(self._detect_phone_format).unique()
            )
            format_issues["phone"] = list(phone_formats)

        # Analyze date formats
        date_columns = ["date_of_birth", "created_date"]
        for col in date_columns:
            if col in df.columns:
                date_formats = df[col].dropna().apply(self._detect_date_format).unique()
                format_issues[col] = list(date_formats)

        logger.debug(
            f"Format analysis found variations in {len(format_issues)} columns"
        )
        return format_issues

    def _detect_phone_format(self, phone: str) -> str:
        """Detect phone number format pattern.

        Args:
            phone: Phone number string

        Returns:
            Format pattern description
        """
        phone_str = str(phone).strip()

        if re.match(r"^\d{3}-\d{3}-\d{4}$", phone_str):
            return "XXX-XXX-XXXX"
        elif re.match(r"^\(\d{3}\)\s*\d{3}-\d{4}$", phone_str):
            return "(XXX) XXX-XXXX"
        elif re.match(r"^\d{3}\.\d{3}\.\d{4}$", phone_str):
            return "XXX.XXX.XXXX"
        elif re.match(r"^\d{10}$", phone_str):
            return "XXXXXXXXXX"
        else:
            return "OTHER"

    def _detect_date_format(self, date: str) -> str:
        """Detect date format pattern.

        Args:
            date: Date string

        Returns:
            Format pattern description
        """
        date_str = str(date).strip()

        if date_str.lower() == "invalid_date":
            return "INVALID"
        elif re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
            return "YYYY-MM-DD"
        elif re.match(r"^\d{4}/\d{2}/\d{2}$", date_str):
            return "YYYY/MM/DD"
        elif re.match(r"^\d{2}/\d{2}/\d{4}$", date_str):
            return "MM/DD/YYYY"
        elif re.match(r"^\d{2}-\d{2}-\d{4}$", date_str):
            return "DD-MM-YYYY"
        else:
            return "OTHER"

    def _analyze_uniqueness(self, df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
        """Check uniqueness constraints.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary with uniqueness analysis for each column
        """
        uniqueness = {}

        for col in df.columns:
            unique_count = df[col].nunique()
            total_count = df[col].notna().sum()
            duplicates = total_count - unique_count if total_count > 0 else 0

            # Check if column should be unique based on schema
            should_be_unique = self.schema.get(col, {}).get("unique", False)

            uniqueness[col] = {
                "unique_count": unique_count,
                "total_count": total_count,
                "duplicates": duplicates,
                "is_unique": duplicates == 0,
                "should_be_unique": should_be_unique,
                "violation": should_be_unique and duplicates > 0,
            }

        logger.debug("Uniqueness analysis complete")
        return uniqueness

    def _analyze_invalid_values(
        self, df: pd.DataFrame
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Detect invalid values based on schema rules.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary mapping column names to lists of invalid value examples
        """
        invalid_values = {}

        for col in df.columns:
            col_schema = self.schema.get(col, {})
            col_invalids = []

            # Check numeric ranges
            if col_schema.get("type") in ["int", "float"]:
                min_val = col_schema.get("min_value")
                max_val = col_schema.get("max_value")

                if min_val is not None:
                    below_min = df[df[col] < min_val]
                    if not below_min.empty:
                        for idx, row in below_min.head(3).iterrows():
                            col_invalids.append(
                                {
                                    "row": int(idx),
                                    "value": row[col],
                                    "reason": f"Below minimum ({min_val})",
                                }
                            )

                if max_val is not None:
                    above_max = df[df[col] > max_val]
                    if not above_max.empty:
                        for idx, row in above_max.head(3).iterrows():
                            col_invalids.append(
                                {
                                    "row": int(idx),
                                    "value": row[col],
                                    "reason": f"Above maximum ({max_val})",
                                }
                            )

            # Check allowed values for categorical columns
            if "allowed_values" in col_schema:
                allowed = col_schema["allowed_values"]
                invalid_rows = df[~df[col].isin(allowed) & df[col].notna()]

                for idx, row in invalid_rows.head(3).iterrows():
                    col_invalids.append(
                        {
                            "row": int(idx),
                            "value": row[col],
                            "reason": f"Not in allowed values: {allowed}",
                        }
                    )

            if col_invalids:
                invalid_values[col] = col_invalids

        logger.debug(f"Found invalid values in {len(invalid_values)} columns")
        return invalid_values

    def _analyze_categorical_validity(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Analyze categorical columns for unexpected values.

        Args:
            df: DataFrame to analyze

        Returns:
            Dictionary with categorical analysis
        """
        categorical_analysis = {}

        for col in df.columns:
            col_schema = self.schema.get(col, {})

            if "allowed_values" in col_schema:
                allowed = set(col_schema["allowed_values"])
                actual = set(df[col].dropna().unique())

                unexpected = actual - allowed
                missing = allowed - actual

                categorical_analysis[col] = {
                    "allowed": list(allowed),
                    "actual": list(actual),
                    "unexpected": list(unexpected),
                    "missing_categories": list(missing),
                    "valid": len(unexpected) == 0,
                }

        return categorical_analysis

    def _compile_issues(self, df: pd.DataFrame) -> None:
        """Compile all detected issues into a structured list.

        Args:
            df: DataFrame being profiled
        """
        issues = []

        # Completeness issues
        for col, pct in self.profile_results["completeness"].items():
            if pct < 100:
                missing_count = int(len(df) * (100 - pct) / 100)
                issues.append(
                    {
                        "type": "completeness",
                        "severity": "high" if pct < 90 else "medium",
                        "column": col,
                        "description": f"{missing_count} missing values ({100 - pct:.1f}%)",
                        "example_rows": df[df[col].isna()].head(2).index.tolist(),
                    }
                )

        # Data type mismatches
        for col, types in self.profile_results["data_types"].items():
            if not types["match"]:
                issues.append(
                    {
                        "type": "data_type",
                        "severity": "critical",
                        "column": col,
                        "description": f"Type mismatch: got {types['actual']}, expected {types['expected']}",
                        "example_rows": [],
                    }
                )

        # Format inconsistencies
        for col, formats in self.profile_results["format_issues"].items():
            if len(formats) > 1:
                issues.append(
                    {
                        "type": "format",
                        "severity": "medium",
                        "column": col,
                        "description": f"Multiple formats detected: {', '.join(formats)}",
                        "example_rows": [],
                    }
                )

        # Uniqueness violations
        for col, uniq_data in self.profile_results["uniqueness"].items():
            if uniq_data["violation"]:
                issues.append(
                    {
                        "type": "uniqueness",
                        "severity": "critical",
                        "column": col,
                        "description": f"{uniq_data['duplicates']} duplicate values (should be unique)",
                        "example_rows": [],
                    }
                )

        # Invalid values
        for col, invalids in self.profile_results["invalid_values"].items():
            for invalid in invalids[:3]:  # Limit to first 3 examples
                issues.append(
                    {
                        "type": "invalid_value",
                        "severity": "high",
                        "column": col,
                        "description": f"Row {invalid['row']}: {invalid['value']} - {invalid['reason']}",
                        "example_rows": [invalid["row"]],
                    }
                )

        # Categorical validity issues
        for col, cat_data in self.profile_results["categorical_validity"].items():
            if not cat_data["valid"]:
                issues.append(
                    {
                        "type": "categorical",
                        "severity": "high",
                        "column": col,
                        "description": f"Unexpected values: {cat_data['unexpected']}",
                        "example_rows": [],
                    }
                )

        self.profile_results["issues"] = issues

    def _categorize_severity(self) -> Dict[str, int]:
        """Categorize issues by severity level.

        Returns:
            Dictionary with counts for each severity level
        """
        severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

        for issue in self.profile_results["issues"]:
            severity = issue.get("severity", "low")
            severity_counts[severity] += 1

        return severity_counts

    def generate_report(self) -> str:
        """Generate human-readable data quality report.

        Returns:
            Formatted report string
        """
        if not self.profile_results:
            return "No profiling results available. Run profile() first."

        lines = [
            "=" * 80,
            "DATA QUALITY PROFILE REPORT",
            "=" * 80,
            f"Generated: {get_timestamp()}",
            f"Total Rows: {self.profile_results['row_count']}",
            f"Total Columns: {self.profile_results['column_count']}",
            "",
            "COMPLETENESS:",
            "-" * 80,
        ]

        # Completeness section
        for col, pct in sorted(self.profile_results["completeness"].items()):
            status = "✓" if pct == 100 else "✗"
            missing_count = int(self.profile_results["row_count"] * (100 - pct) / 100)
            lines.append(f"  {status} {col:20s}: {pct:6.1f}% ({missing_count} missing)")

        lines.extend(["", "DATA TYPES:", "-" * 80])

        # Data types section
        for col, types in sorted(self.profile_results["data_types"].items()):
            status = "✓" if types["match"] else "✗"
            lines.append(
                f"  {status} {col:20s}: {types['actual']:10s} (expected: {types['expected']})"
            )

        lines.extend(["", "QUALITY ISSUES:", "-" * 80])

        # Issues section
        if not self.profile_results["issues"]:
            lines.append("  No issues detected! ✓")
        else:
            # Group by column
            issues_by_column = {}
            for issue in self.profile_results["issues"]:
                col = issue["column"]
                if col not in issues_by_column:
                    issues_by_column[col] = []
                issues_by_column[col].append(issue)

            issue_num = 1
            for col in sorted(issues_by_column.keys()):
                lines.append(f"\n  Column: {col}")
                for issue in issues_by_column[col]:
                    severity_marker = {
                        "critical": "CRITICAL",
                        "high": "HIGH",
                        "medium": "MEDIUM",
                        "low": "LOW",
                    }.get(issue["severity"], "LOW")

                    lines.append(
                        f"    {issue_num}. [{severity_marker}] {issue['description']}"
                    )
                    if issue["example_rows"]:
                        lines.append(f"       Example rows: {issue['example_rows']}")
                    issue_num += 1

        lines.extend(["", "SEVERITY SUMMARY:", "-" * 80])
        severity = self.profile_results["severity"]
        lines.append(f"  Critical (blocks processing): {severity['critical']}")
        lines.append(f"  High (data incorrect):        {severity['high']}")
        lines.append(f"  Medium (needs cleaning):      {severity['medium']}")
        lines.append(f"  Low (informational):          {severity['low']}")

        lines.extend(["", "=" * 80])

        return "\n".join(lines)
