"""Unit tests for data profiling."""

import pandas as pd

from pipeline.profiling.profiler import DataProfiler


def test_profiler_returns_expected_sections(config, raw_df: pd.DataFrame) -> None:
    """Profiler output should include all analysis sections and metadata."""
    profiler = DataProfiler(config)

    results = profiler.profile(raw_df)

    assert results["row_count"] == len(raw_df)
    assert results["column_count"] == len(raw_df.columns)
    assert "completeness" in results
    assert "data_types" in results
    assert "issues" in results
    assert "severity" in results


def test_profiler_report_contains_required_headings(config, raw_df: pd.DataFrame) -> None:
    """Generated quality report should follow expected format sections."""
    profiler = DataProfiler(config)
    profiler.profile(raw_df)

    report = profiler.generate_report()

    assert "DATA QUALITY PROFILE REPORT" in report
    assert "COMPLETENESS:" in report
    assert "DATA TYPES:" in report
    assert "QUALITY ISSUES:" in report
    assert "SEVERITY:" in report
    assert "SEVERITY:" in report
