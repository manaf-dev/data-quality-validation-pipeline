"""Pipeline orchestration module.

This module coordinates the execution of all pipeline stages and manages
the end-to-end data processing workflow.
"""

from src.pipeline.cleaner import DataCleaner
from src.pipeline.masker import PIIMasker
from src.pipeline.pii_detector import PIIDetector
from src.pipeline.profiler import DataProfiler
from src.pipeline.utils import (
    Config,
    load_dataframe,
    save_dataframe,
    save_report,
    setup_logging,
)
from src.pipeline.validator import DataValidator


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
        self.pii_detector = PIIDetector(self.config)
        self.validator = DataValidator(self.config)
        self.cleaner = DataCleaner(self.config)
        self.masker = PIIMasker(self.config)

        # Shared storage for intermediate results
        self.orginal_df = None


if __name__ == "__main__":
    pipeline = DataPipeline()
    pipeline.logger.info("Starting data pipeline")
    pipeline.logger.info("Loading data")

    pipeline.orginal_df = load_dataframe("data/raw/customers_raw.csv")
    pipeline.logger.info(
        f"Loaded {len(pipeline.orginal_df)} rows, {len(pipeline.orginal_df.columns)} columns"
    )

    pipeline.logger.info("Running data profiling")
    pipeline.profiler.profile(pipeline.orginal_df)
    pipeline.logger.info("Data profiling complete")
    pipeline.logger.info("generate profile report...")
    report = pipeline.profiler.generate_report()
    report_path = "reports/data_quality_report.txt"
    save_report(report, report_path)
    pipeline.logger.info(f"Report saved to {report_path}")

    pipeline.logger.info("Running PII detection")
    pipeline.pii_detector.detect(pipeline.orginal_df)
    pipeline.logger.info("PII detection complete")
    pii_report = pipeline.pii_detector.generate_report()
    pii_report_path = "reports/pii_detection_report.txt"
    save_report(pii_report, pii_report_path)
    pipeline.logger.info(f"PII report saved to {pii_report_path}")

    pipeline.logger.info("Running validation on raw data")
    raw_validation_results = pipeline.validator.validate(pipeline.orginal_df)
    validation_report = pipeline.validator.generate_report()
    validation_report_path = "reports/validation_results.txt"
    save_report(validation_report, validation_report_path)
    pipeline.logger.info(f"Validation report saved to {validation_report_path}")

    pipeline.logger.info("Running data cleaning")
    cleaned_df = pipeline.cleaner.clean(pipeline.orginal_df)
    cleaned_path = "data/cleaned/customers_cleaned.csv"
    save_dataframe(cleaned_df, cleaned_path)
    pipeline.logger.info(f"Cleaned data saved to {cleaned_path}")

    pipeline.logger.info("Running validation on cleaned data")
    cleaned_validation_results = pipeline.validator.validate(cleaned_df)
    cleaning_report = pipeline.cleaner.generate_report(
        pre_validation=raw_validation_results,
        post_validation=cleaned_validation_results,
    )
    cleaning_report_path = "reports/cleaning_log.txt"
    save_report(cleaning_report, cleaning_report_path)
    pipeline.logger.info(f"Cleaning log saved to {cleaning_report_path}")

    pipeline.logger.info("Running masking on cleaned data")
    masked_df = pipeline.masker.mask(cleaned_df)
    masked_path = "data/cleaned/customers_masked.csv"
    save_dataframe(masked_df, masked_path)
    masked_report = pipeline.masker.generate_report(
        original_df=cleaned_df,
        masked_df=masked_df,
        sample_size=int(pipeline.config.get("reporting.sample_size", 2)),
    )
    masked_report_path = "reports/masked_sample.txt"
    save_report(masked_report, masked_report_path)
    pipeline.logger.info(f"Masked sample report saved to {masked_report_path}")
