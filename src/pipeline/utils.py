"""Utility functions and classes for the PII Data Pipeline.

This module provides shared utilities used across the pipeline including:
- Configuration loading
- Logging setup
- Common data type conversions
"""

import logging
import os
from datetime import datetime
from typing import Any, Dict, Optional

import pandas as pd
import yaml


class Config:
    """Configuration manager for the pipeline.

    Loads and provides access to configuration from YAML file.
    Implements singleton pattern to ensure single config instance.
    """

    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Config, cls).__new__(cls)
        return cls._instance

    def load(self, config_path: str = "config/pipeline_config.yaml") -> None:
        """Load configuration from YAML file.

        Args:
            config_path: Path to configuration file

        Raises:
            FileNotFoundError: If config file doesn't exist
            yaml.YAMLError: If config file is malformed
        """
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

        with open(config_path, "r") as f:
            self._config = yaml.safe_load(f)

        logging.info(f"Configuration loaded from {config_path}")

    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value by dot-separated key path.

        Args:
            key: Dot-separated key path (e.g., 'schema.customer_id.type')
            default: Default value if key not found

        Returns:
            Configuration value or default

        Example:
            >>> config = Config()
            >>> config.get('schema.customer_id.type')
            'int'
        """
        if self._config is None:
            raise RuntimeError("Configuration not loaded. Call load() first.")

        keys = key.split(".")
        value = self._config

        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default

        return value

    def get_schema(self) -> Dict[str, Dict[str, Any]]:
        """Get the complete data schema configuration.

        Returns:
            Dictionary mapping column names to their schema definitions
        """
        return self.get("schema", {})

    def as_dict(self) -> Dict[str, Any]:
        """Return full loaded configuration dictionary."""
        if self._config is None:
            raise RuntimeError("Configuration not loaded. Call load() first.")
        return self._config


def setup_logging(
    log_level: str = "INFO", log_file: Optional[str] = None, console: bool = True
) -> logging.Logger:
    """Configure logging for the pipeline.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional log file path
        console: Whether to log to console

    Returns:
        Configured logger instance
    """
    # Create logs directory if needed
    if log_file:
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    # Configure root logger
    logger = logging.getLogger("pii_pipeline")
    logger.setLevel(getattr(logging, log_level.upper()))

    # Clear any existing handlers
    logger.handlers.clear()

    # Create formatter
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Add console handler
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(getattr(logging, log_level.upper()))
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # Add file handler
    if log_file:
        # Replace {timestamp} placeholder
        if "{timestamp}" in log_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            log_file = log_file.replace("{timestamp}", timestamp)

        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)  # Always DEBUG for file
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        logger.info(f"Logging to file: {log_file}")

    return logger


def get_timestamp() -> str:
    """Get current timestamp in standard format.

    Returns:
        Timestamp string in format YYYY-MM-DD HH:MM:SS
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_dataframe(filepath: str) -> pd.DataFrame:
    """Load DataFrame from CSV with proper error handling.

    Args:
        filepath: Input file path

    Returns:
        Loaded DataFrame

    Raises:
        FileNotFoundError: If file doesn't exist
        pd.errors.ParserError: If file is malformed
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Input file not found: {filepath}")

    try:
        df = pd.read_csv(filepath)
        logging.info(
            f"Loaded data from {filepath} ({len(df)} rows, {len(df.columns)} columns)"
        )

        return df

    except Exception as e:
        logging.error(f"Failed to load DataFrame from {filepath}: {str(e)}")
        raise


def save_report(content: str, filepath: str) -> None:
    """Save text report to file.

    Args:
        content: Report content
        filepath: Output file path

    Raises:
        IOError: If save fails
    """
    try:
        # Ensure output directory exists
        output_dir = os.path.dirname(filepath)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        # Save report
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        logging.info(f"Saved report to {filepath}")

    except Exception as e:
        logging.error(f"Failed to save report to {filepath}: {str(e)}")
        raise IOError(f"Failed to save report: {str(e)}")


def save_dataframe(df: pd.DataFrame, filepath: str) -> None:
    """Save DataFrame to CSV with output directory creation and logging."""
    try:
        output_dir = os.path.dirname(filepath)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        df.to_csv(filepath, index=False)
        logging.info(f"Saved dataframe to {filepath} ({len(df)} rows)")

    except Exception as e:
        logging.error(f"Failed to save dataframe to {filepath}: {str(e)}")
        raise IOError(f"Failed to save dataframe: {str(e)}")
