"""Utility functions and classes for the PII Data Pipeline.

This module provides shared utilities used across the pipeline including:
- Configuration loading
- Logging setup
- Common data type conversions
"""

import logging
import os
from typing import Any, Dict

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
