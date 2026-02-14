"""Pipeline orchestration module.

This module coordinates the execution of all pipeline stages and manages
the end-to-end data processing workflow.
"""

from .profiler import DataProfiler
from .utils import Config, setup_logging


class DataPipeline:
    """DataPipeline class for orchestrating the data processing pipeline."""

    def __init__(self, config_path: str = "config/pipeline_config.yaml") -> None:
        """Initialize the DataPipeline instance.

        Args:
            config_path (str, optional): Path to the configuration file. Defaults to "config/pipeline_config.yaml".
        """
        # Load configuration
        self.config = Config()
        self.config.load()

        # Setup logging
        log_config = self.config.get("logging", {})
        self.logger = setup_logging(
            log_level=log_config.get("level", "INFO"),
            log_file=log_config.get("file", "logs/pipeline_{timestamp}.log"),
            console=log_config.get("console", True),
        )

        # Initialize other pipeline stages
        self.profiler = DataProfiler(self.config)
