"""Validation checks and execution engine built on pandera."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd
import pandera.pandas as pa

_DATE_FORMATS = ["%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y", "%d-%m-%Y"]


@dataclass(frozen=True)
class CheckFailure:
    column: str
    row_number: int
    row_index: int
    value: Any
    message: str
    severity: str = "error"


@dataclass
class ColumnCheckResult:
    column: str
    check_name: str
    passed: bool
    failures: List[CheckFailure] = field(default_factory=list)


@dataclass
class ValidationReport:
    column_results: List[ColumnCheckResult] = field(default_factory=list)
    _failed_row_numbers: Optional[Set[int]] = field(default=None, repr=False)

    def add(self, result: ColumnCheckResult) -> None:
        self.column_results.append(result)
        self._failed_row_numbers = None

    @property
    def failed_row_numbers(self) -> Set[int]:
        if self._failed_row_numbers is None:
            self._failed_row_numbers = {
                f.row_number
                for cr in self.column_results
                for f in cr.failures
                if f.severity == "error"
            }
        return self._failed_row_numbers

    @property
    def failures_by_column(self) -> Dict[str, List[CheckFailure]]:
        result: Dict[str, List[CheckFailure]] = {}
        for cr in self.column_results:
            if cr.failures:
                result.setdefault(cr.column, []).extend(cr.failures)
        return result

    @property
    def all_failures(self) -> List[CheckFailure]:
        return [f for cr in self.column_results for f in cr.failures]

    def as_legacy_dict(self, row_count: int) -> Dict[str, Any]:
        by_col: Dict[str, List[Dict[str, Any]]] = {}
        for col, failures in self.failures_by_column.items():
            by_col[col] = [
                {
                    "row_number": f.row_number,
                    "value": f.value,
                    "message": f.message,
                    "severity": f.severity,
                }
                for f in failures
            ]

        failed_rows = len(self.failed_row_numbers)
        passed_rows = row_count - failed_rows

        all_check_names = {cr.check_name for cr in self.column_results}
        failed_check_names = {
            cr.check_name for cr in self.column_results if not cr.passed
        }
        total_checks = len(all_check_names)
        fail_count = len(failed_check_names)
        pass_count = total_checks - fail_count
        pass_rate = (pass_count / total_checks * 100.0) if total_checks else 0.0

        return {
            "row_count": row_count,
            "passed_rows": passed_rows,
            "failed_rows": failed_rows,
            "total_checks": total_checks,
            "pass_count": pass_count,
            "fail_count": fail_count,
            "pass_rate": round(pass_rate, 1),
            "failures_by_column": by_col,
            "failures_by_row": self._failures_by_row(),
        }

    def _failures_by_row(self) -> Dict[int, List[Dict[str, Any]]]:
        by_row: Dict[int, List[Dict[str, Any]]] = {}
        for f in self.all_failures:
            by_row.setdefault(f.row_number, []).append(
                {"column": f.column, "message": f.message, "value": f.value}
            )
        return by_row


@dataclass(frozen=True)
class CheckDescriptor:
    name: str
    check: pa.Check
    message: str
    severity: str = "error"


def _is_null(value: Any) -> bool:
    if value is None:
        return True
    try:
        return pd.isna(value)
    except (TypeError, ValueError):
        return False


def _as_str(value: Any) -> str:
    return "" if _is_null(value) else str(value).strip()


def _blank(value: Any) -> bool:
    return _is_null(value) or _as_str(value) == ""


def _parse_date(value: Any) -> Optional[date]:
    text = _as_str(value)
    if not text or "invalid" in text.lower():
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _age_years(dob: date) -> int:
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _placeholder_set(cleaning_imputation: Optional[Dict[str, Any]]) -> Set[str]:
    imputation = cleaning_imputation or {}
    return {
        str(value).strip().lower()
        for value in imputation.values()
        if value is not None and str(value).strip() != ""
    }


def _pd_check(name: str, fn) -> pa.Check:
    return pa.Check(fn, name=name)


def build_checks_from_schema(
    schema_config: Dict[str, Dict[str, Any]],
    cleaning_imputation: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[CheckDescriptor]]:
    placeholders = _placeholder_set(cleaning_imputation)
    checks_by_column: Dict[str, List[CheckDescriptor]] = {}

    for column, rules in schema_config.items():
        col_checks: List[CheckDescriptor] = []
        expected_type = str(rules.get("type", "string")).strip().lower()

        if not bool(rules.get("nullable", True)):
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::not_null",
                    check=_pd_check(
                        f"{column}::not_null",
                        lambda s: ~s.apply(_blank),
                    ),
                    message="Value must not be null or empty",
                )
            )

        if expected_type == "int":
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::is_integer",
                    check=_pd_check(
                        f"{column}::is_integer",
                        lambda s: s.apply(
                            lambda v: True
                            if _blank(v)
                            else (
                                float(v).is_integer()
                                if str(v).strip() not in {"", "nan", "None"}
                                else True
                            )
                        ),
                    ),
                    message="Value must be a whole number (integer)",
                )
            )

        if expected_type == "float":
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::is_numeric",
                    check=_pd_check(
                        f"{column}::is_numeric",
                        lambda s: s.apply(
                            lambda v: True if _blank(v) else pd.notna(pd.to_numeric(v, errors="coerce"))
                        ),
                    ),
                    message="Value must be numeric",
                )
            )

        if bool(rules.get("unique", False)):
            def _unique(series: pd.Series) -> pd.Series:
                non_blank = series[~series.apply(_blank)]
                duplicate_idx = non_blank[non_blank.duplicated(keep=False)].index
                result = pd.Series(True, index=series.index)
                result.loc[duplicate_idx] = False
                return result

            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::unique",
                    check=_pd_check(f"{column}::unique", _unique),
                    message="Value must be unique across the dataset (duplicate detected)",
                )
            )

        if expected_type in {"int", "float"} and "min_value" in rules:
            min_value = float(rules["min_value"])
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::min_value",
                    check=_pd_check(
                        f"{column}::min_value",
                        lambda s, min_value=min_value: s.apply(
                            lambda v: True
                            if _blank(v)
                            else (
                                True
                                if pd.isna(pd.to_numeric(v, errors="coerce"))
                                else float(pd.to_numeric(v, errors="coerce")) >= min_value
                            )
                        ),
                    ),
                    message=f"Value must be >= {min_value:g}",
                )
            )

        if expected_type in {"int", "float"} and "max_value" in rules:
            max_value = float(rules["max_value"])
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::max_value",
                    check=_pd_check(
                        f"{column}::max_value",
                        lambda s, max_value=max_value: s.apply(
                            lambda v: True
                            if _blank(v)
                            else (
                                True
                                if pd.isna(pd.to_numeric(v, errors="coerce"))
                                else float(pd.to_numeric(v, errors="coerce")) <= max_value
                            )
                        ),
                    ),
                    message=f"Value must be <= {max_value:g}",
                )
            )

        if expected_type == "string":
            if "min_length" in rules:
                min_length = int(rules["min_length"])
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::min_length",
                        check=_pd_check(
                            f"{column}::min_length",
                            lambda s, min_length=min_length: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (_as_str(v).lower() in placeholders or len(_as_str(v)) >= min_length)
                            ),
                        ),
                        message=f"Value must be at least {min_length} character(s) long",
                    )
                )

            if "max_length" in rules:
                max_length = int(rules["max_length"])
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::max_length",
                        check=_pd_check(
                            f"{column}::max_length",
                            lambda s, max_length=max_length: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (_as_str(v).lower() in placeholders or len(_as_str(v)) <= max_length)
                            ),
                        ),
                        message=f"Value must be no more than {max_length} character(s) long",
                    )
                )

            if "pattern" in rules:
                pattern = str(rules["pattern"])
                regex = re.compile(pattern)
                message = f"Value does not match required pattern: {pattern}"
                if column == "email":
                    message = "Value must be a valid email address (user@domain.tld)"
                if column == "phone":
                    message = "Value must be in XXX-XXX-XXXX format"

                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::pattern",
                        check=_pd_check(
                            f"{column}::pattern",
                            lambda s, regex=regex: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (_as_str(v).lower() in placeholders or bool(regex.fullmatch(_as_str(v))))
                            ),
                        ),
                        message=message,
                    )
                )

            if "allowed_values" in rules:
                allowed = list(rules["allowed_values"])
                allowed_set = {str(v).strip().lower() for v in allowed} | placeholders
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::allowed_values",
                        check=_pd_check(
                            f"{column}::allowed_values",
                            lambda s, allowed_set=allowed_set: s.apply(
                                lambda v: True if _blank(v) else _as_str(v).lower() in allowed_set
                            ),
                        ),
                        message=f"Value must be one of: {allowed}",
                    )
                )

        if expected_type == "date":
            fmt = str(rules.get("format", "%Y-%m-%d"))
            col_checks.append(
                CheckDescriptor(
                    name=f"{column}::date_format",
                    check=_pd_check(
                        f"{column}::date_format",
                        lambda s, fmt=fmt: s.apply(
                            lambda v: True
                            if _blank(v)
                            else (
                                True
                                if _as_str(v).lower() in placeholders
                                else (
                                    False
                                    if "invalid" in _as_str(v).lower()
                                    else _can_parse(_as_str(v), fmt)
                                )
                            )
                        ),
                    ),
                    message=f"Value must be a valid date in {fmt} format",
                )
            )

            if "max_age_years" in rules:
                max_age = int(rules["max_age_years"])
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::max_age",
                        check=_pd_check(
                            f"{column}::max_age",
                            lambda s, max_age=max_age: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (
                                    True
                                    if _as_str(v).lower() in placeholders
                                    else (
                                        True
                                        if _parse_date(v) is None
                                        else _age_years(_parse_date(v)) <= max_age
                                    )
                                )
                            ),
                        ),
                        message=f"Date implies age > {max_age} years (implausible)",
                    )
                )

            if column == "date_of_birth":
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::underage_warning",
                        check=_pd_check(
                            f"{column}::underage_warning",
                            lambda s: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (
                                    True
                                    if _as_str(v).lower() in placeholders
                                    else (
                                        True
                                        if _parse_date(v) is None
                                        else _age_years(_parse_date(v)) >= 18
                                    )
                                )
                            ),
                        ),
                        message="Customer appears to be under 18 years old (regulatory flag)",
                        severity="warning",
                    )
                )

            if column == "created_date":
                today = date.today()
                col_checks.append(
                    CheckDescriptor(
                        name=f"{column}::not_future",
                        check=_pd_check(
                            f"{column}::not_future",
                            lambda s, today=today: s.apply(
                                lambda v: True
                                if _blank(v)
                                else (
                                    True
                                    if _as_str(v).lower() in placeholders
                                    else (
                                        True
                                        if _parse_date(v) is None
                                        else _parse_date(v) <= today
                                    )
                                )
                            ),
                        ),
                        message="Created date must not be in the future",
                        severity="warning",
                    )
                )

        checks_by_column[column] = col_checks

    return checks_by_column


def _can_parse(value: str, fmt: str) -> bool:
    try:
        datetime.strptime(value, fmt)
        return True
    except ValueError:
        return False


def _build_schema(checks_by_column: Dict[str, List[CheckDescriptor]]) -> pa.DataFrameSchema:
    columns = {
        column: pa.Column(
            dtype=object,
            nullable=True,
            required=True,
            checks=[descriptor.check for descriptor in descriptors],
        )
        for column, descriptors in checks_by_column.items()
    }
    return pa.DataFrameSchema(columns=columns, strict=False, coerce=False)


def _extract_failures(
    failure_cases: pd.DataFrame,
    column: str,
    check_name: str,
    series: pd.Series,
    message: str,
    severity: str,
) -> List[CheckFailure]:
    if failure_cases.empty:
        return []

    subset = failure_cases[
        (failure_cases["column"] == column) & (failure_cases["check"] == check_name)
    ]
    failures: List[CheckFailure] = []

    for _, row in subset.iterrows():
        index_value = row.get("index")
        if pd.isna(index_value):
            row_index = 0
            row_number = 0
            value = row.get("failure_case")
        else:
            row_index = int(index_value)
            row_number = row_index + 1
            value = series.iloc[row_index] if 0 <= row_index < len(series) else row.get("failure_case")

        failures.append(
            CheckFailure(
                column=column,
                row_number=row_number,
                row_index=row_index,
                value=value,
                message=message,
                severity=severity,
            )
        )

    return failures


def run_validation(
    df: pd.DataFrame,
    schema_config: Dict[str, Dict[str, Any]],
    cleaning_imputation: Optional[Dict[str, Any]] = None,
) -> Tuple[ValidationReport, int]:
    normalized_df = df.copy()
    normalized_df.columns = [str(col).strip() for col in normalized_df.columns]
    row_count = len(normalized_df)

    checks_by_column = build_checks_from_schema(schema_config, cleaning_imputation)
    report = ValidationReport()

    missing_columns = [c for c in checks_by_column if c not in normalized_df.columns]
    for column in missing_columns:
        report.add(
            ColumnCheckResult(
                column=column,
                check_name=f"{column}::column_present",
                passed=False,
                failures=[
                    CheckFailure(
                        column=column,
                        row_number=0,
                        row_index=0,
                        value="<column missing>",
                        message=f"Column '{column}' is required but not found in dataset",
                        severity="error",
                    )
                ],
            )
        )

    present_checks = {
        column: descriptors
        for column, descriptors in checks_by_column.items()
        if column in normalized_df.columns
    }

    if not present_checks:
        return report, row_count

    schema = _build_schema(present_checks)
    failure_cases = pd.DataFrame(columns=["column", "check", "index", "failure_case"])

    try:
        schema.validate(normalized_df, lazy=True)
    except pa.errors.SchemaErrors as exc:
        failure_cases = exc.failure_cases.copy()

    for column, descriptors in present_checks.items():
        series = normalized_df[column]
        for descriptor in descriptors:
            failures = _extract_failures(
                failure_cases=failure_cases,
                column=column,
                check_name=descriptor.name,
                series=series,
                message=descriptor.message,
                severity=descriptor.severity,
            )
            report.add(
                ColumnCheckResult(
                    column=column,
                    check_name=descriptor.name,
                    passed=not any(f.severity == "error" for f in failures),
                    failures=failures,
                )
            )

    return report, row_count
