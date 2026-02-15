"""Unit tests for shared utility functions."""

from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from src.pipeline.utils import (
    Config,
    get_timestamp,
    load_dataframe,
    save_dataframe,
    save_report,
    setup_logging,
)


def test_config_get_and_schema() -> None:
    """Config loader should read YAML and expose nested keys/schema."""
    cfg = Config()
    cfg.load("config/pipeline_config.yaml")

    assert cfg.get("schema.customer_id.type") == "int"
    assert "customer_id" in cfg.get_schema()


def test_config_load_missing_file_raises() -> None:
    """Config.load should raise when YAML file is missing."""
    cfg = Config()
    with pytest.raises(FileNotFoundError):
        cfg.load("config/does_not_exist.yaml")


def test_get_timestamp_format() -> None:
    """Timestamp helper should return parseable standard datetime string."""
    ts = get_timestamp()
    parsed = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    assert parsed.year >= 2020


def test_save_and_load_dataframe_roundtrip(tmp_path: Path) -> None:
    """DataFrame save/load helpers should preserve content."""
    original = pd.DataFrame(
        {
            "customer_id": [1, 2],
            "email": ["a@example.com", "b@example.com"],
        }
    )
    output = tmp_path / "sample.csv"

    save_dataframe(original, str(output))
    loaded = load_dataframe(str(output))

    pd.testing.assert_frame_equal(original, loaded)


def test_save_report_writes_file(tmp_path: Path) -> None:
    """Report writer should create target file with expected content."""
    report_path = tmp_path / "report.txt"
    content = "hello report"

    save_report(content, str(report_path))

    assert report_path.exists()
    assert report_path.read_text() == content


def test_setup_logging_creates_log_file(tmp_path: Path) -> None:
    """Logging setup should write to a timestamped file path."""
    log_template = tmp_path / "pipeline_{timestamp}.log"

    logger = setup_logging(log_level="INFO", log_file=str(log_template), console=False)
    logger.info("test message")

    log_files = list(tmp_path.glob("pipeline_*.log"))
    assert log_files
    assert "test message" in log_files[0].read_text()
