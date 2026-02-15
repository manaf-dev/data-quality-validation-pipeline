"""Pipeline orchestration module.

This module executes the full data workflow from load to saved outputs.
"""

import os
from typing import Any, Dict

from src.pipeline.cleaner import DataCleaner
from src.pipeline.masker import PIIMasker
from src.pipeline.pii_detector import PIIDetector
from src.pipeline.pipeline_execution_report import build_pipeline_execution_report
from src.pipeline.profiler import DataProfiler
from src.pipeline.utils import (
    Config,
    get_timestamp,
    load_dataframe,
    save_dataframe,
    save_report,
    setup_logging,
)
from src.pipeline.validator import DataValidator


class DataPipeline:
    """Orchestrate all data pipeline stages and reporting."""

    def __init__(self, config_path: str = "config/pipeline_config.yaml") -> None:
        """Initialize pipeline components and logging."""
        self.config = Config()
        self.config.load(config_path)

        log_config = self.config.get("logging", {})
        self.logger = setup_logging(
            log_level=log_config.get("level", "INFO"),
            log_file=log_config.get("file", "logs/pipeline_{timestamp}.log"),
            console=log_config.get("console", True),
        )

        self.profiler = DataProfiler(self.config)
        self.pii_detector = PIIDetector(self.config)
        self.validator = DataValidator(self.config)
        self.cleaner = DataCleaner(self.config)
        self.masker = PIIMasker(self.config)

    def run(
        self,
        input_path: str = "data/raw/customers_raw.csv",
        reports_dir: str | None = None,
        output_dir: str | None = None,
        dry_run: bool = False,
    ) -> int:
        """Execute full workflow and return process exit code."""
        stage_results = []
        timestamp = get_timestamp()
        output_cfg = self.config.get("pipeline.output", {})
        reports_output_dir = reports_dir or output_cfg.get("reports_dir", "reports")
        cleaned_output_dir = output_dir or "data/cleaned"
        cleaned_path = os.path.join(
            cleaned_output_dir,
            output_cfg.get("cleaned_filename", "customers_cleaned.csv"),
        )
        masked_path = os.path.join(
            cleaned_output_dir,
            output_cfg.get("masked_filename", "customers_masked.csv"),
        )

        report_paths = {
            "data_quality": os.path.join(reports_output_dir, "data_quality_report.txt"),
            "validation_raw": os.path.join(
                reports_output_dir, "validation_results_raw.txt"
            ),
            "validation_cleaned": os.path.join(
                reports_output_dir, "validation_results_cleaned.txt"
            ),
            "pii": os.path.join(reports_output_dir, "pii_detection_report.txt"),
            "cleaning": os.path.join(reports_output_dir, "cleaning_log.txt"),
            "masked_sample": os.path.join(reports_output_dir, "masked_sample.txt"),
            "pipeline_execution": os.path.join(
                reports_output_dir, "pipeline_execution_report.txt"
            ),
        }

        status = "SUCCESS ✓"
        quality = "PASS"
        pii_risk = "MITIGATED (all masked)"
        input_rows = 0
        output_rows = 0

        try:
            self.logger.info("Stage LOAD: loading raw data")
            raw_df = load_dataframe(input_path)
            input_rows = len(raw_df)
            stage_results.append(
                {
                    "name": "LOAD",
                    "success": True,
                    "headline": f"Loaded {input_path}",
                    "details": [f"{len(raw_df)} rows, {len(raw_df.columns)} columns"],
                }
            )

            self.logger.info("Stage PROFILE: profiling raw data")
            self.profiler.profile(raw_df)
            if not dry_run:
                save_report(self.profiler.generate_report(), report_paths["data_quality"])
            stage_results.append(
                {
                    "name": "PROFILE",
                    "success": True,
                    "headline": "Profiled raw data quality",
                    "details": [],
                }
            )

            self.logger.info("Stage DETECT PII: scanning raw data")
            pii_results = self.pii_detector.detect(raw_df)
            if not dry_run:
                save_report(self.pii_detector.generate_report(), report_paths["pii"])
            stage_results.append(
                {
                    "name": "DETECT PII",
                    "success": True,
                    "headline": "PII patterns identified",
                    "details": [
                        f"{pii_results['detected_pii']['emails_found']['count']} email addresses",
                        f"{pii_results['detected_pii']['phone_numbers_found']['count']} phone numbers",
                        f"{pii_results['detected_pii']['addresses_found']['count']} addresses",
                        f"{pii_results['detected_pii']['dates_of_birth_found']['count']} dates of birth",
                    ],
                }
            )

            self.logger.info("Stage VALIDATE: validating raw data")
            pre_validation_results = self.validator.validate(raw_df)
            if not dry_run:
                save_report(
                    self.validator.generate_report(),
                    report_paths["validation_raw"],
                )
            stage_results.append(
                {
                    "name": "VALIDATE",
                    "success": pre_validation_results.get("failed_rows", 0) == 0,
                    "headline": (
                        "Passed schema validation"
                        if pre_validation_results.get("failed_rows", 0) == 0
                        else "Validation failed"
                    ),
                    "details": [
                        f"customer_id: {len(raw_df) - _column_fail_count(pre_validation_results, 'customer_id')}/{len(raw_df)} unique",
                        f"first_name: {len(raw_df) - _column_fail_count(pre_validation_results, 'first_name')}/{len(raw_df)} non-null",
                        f"email: {len(raw_df) - _column_fail_count(pre_validation_results, 'email')}/{len(raw_df)} valid format",
                    ],
                }
            )

            self.logger.info("Stage CLEAN: cleaning raw data")
            cleaned_df = self.cleaner.clean(raw_df)
            output_rows = len(cleaned_df)
            if not dry_run:
                save_dataframe(cleaned_df, cleaned_path)
            clean_stats = self.cleaner.results.get("cleaning_stats", {})
            stage_results.append(
                {
                    "name": "CLEAN",
                    "success": True,
                    "headline": "Cleaned and normalized raw dataset",
                    "details": [
                        f"Normalized phone formats ({clean_stats.get('phone_rows_affected', 0)} rows)",
                        f"Normalized date formats ({clean_stats.get('date_rows_affected', 0)} rows)",
                        f"Fixed capitalization ({clean_stats.get('name_rows_affected', 0)} rows)",
                        (
                            "Filled missing values "
                            f"({sum(v.get('filled_rows', 0) for v in clean_stats.get('missing_value_actions', {}).values())} rows)"
                        ),
                    ],
                }
            )

            self.logger.info("Stage REVALIDATE: validating cleaned data")
            cleaned_validation_results = self.validator.validate(cleaned_df)
            if not dry_run:
                cleaning_log = self.cleaner.generate_report(
                    pre_validation=pre_validation_results,
                    post_validation=cleaned_validation_results,
                )
                save_report(cleaning_log, report_paths["cleaning"])
                save_report(
                    self.validator.generate_report(),
                    report_paths["validation_cleaned"],
                )
            stage_results.append(
                {
                    "name": "REVALIDATE",
                    "success": cleaned_validation_results.get("failed_rows", 0) == 0,
                    "headline": (
                        "Passed schema validation after cleaning"
                        if cleaned_validation_results.get("failed_rows", 0) == 0
                        else "Validation still failing after cleaning"
                    ),
                    "details": [
                        f"customer_id: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'customer_id')}/{len(cleaned_df)} unique",
                        f"first_name: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'first_name')}/{len(cleaned_df)} non-null",
                        f"email: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'email')}/{len(cleaned_df)} valid format",
                    ],
                }
            )

            if cleaned_validation_results.get("failed_rows", 0) > 0:
                quality = "FAIL"
                continue_pipeline = bool(
                    self.config.get("validation.on_failure.continue_pipeline", True)
                )
                if not continue_pipeline:
                    raise RuntimeError(
                        "Validation failed after cleaning and continue_pipeline=false"
                    )

            self.logger.info("Stage MASK: masking cleaned data")
            masked_df = self.masker.mask(cleaned_df)
            if not dry_run:
                save_dataframe(masked_df, masked_path)
                masked_sample = self.masker.generate_report(
                    original_df=cleaned_df,
                    masked_df=masked_df,
                    sample_size=int(self.config.get("reporting.sample_size", 2)),
                )
                save_report(masked_sample, report_paths["masked_sample"])
            stage_results.append(
                {
                    "name": "MASK",
                    "success": True,
                    "headline": "Masked all configured PII fields",
                    "details": [
                        "Names: masked",
                        "Emails: masked",
                        "Phones: masked",
                        "Addresses: masked",
                        "DOBs: masked",
                    ],
                }
            )

            if not dry_run:
                stage_results.append(
                    {
                        "name": "SAVE",
                        "success": True,
                        "headline": "Saved datasets and reports",
                        "details": [
                            f"{cleaned_path}",
                            f"{masked_path}",
                            report_paths["data_quality"],
                            report_paths["validation_raw"],
                            report_paths["validation_cleaned"],
                            report_paths["pii"],
                            report_paths["cleaning"],
                            report_paths["masked_sample"],
                        ],
                    }
                )

        except Exception as exc:
            self.logger.exception("Pipeline execution failed")
            status = "FAILED ✗"
            quality = "FAIL"
            pii_risk = "UNKNOWN (pipeline interrupted)"
            stage_results.append(
                {
                    "name": "ERROR",
                    "success": False,
                    "headline": "Pipeline terminated due to unhandled error",
                    "details": [str(exc)],
                }
            )

        if not dry_run:
            execution_report = build_pipeline_execution_report(
                timestamp=timestamp,
                stage_results=stage_results,
                summary={
                    "input_rows": input_rows,
                    "output_rows": output_rows,
                    "quality": quality,
                    "pii_risk": pii_risk,
                    "status": status,
                },
            )
            save_report(execution_report, report_paths["pipeline_execution"])
            self.logger.info(
                "Pipeline execution report saved to %s",
                report_paths["pipeline_execution"],
            )
        else:
            self.logger.info("Dry-run enabled: skipped writing reports and output files")

        return 0 if status.startswith("SUCCESS") else 1


def _column_fail_count(validation_results: Dict[str, Any], column: str) -> int:
    """Estimate number of row-level failures for a given column."""
    failures = validation_results.get("failures_by_column", {}).get(column, [])
    rows = {
        failure.get("row_number")
        for failure in failures
        if failure.get("row_number") != "N/A"
    }
    return len(rows)


if __name__ == "__main__":
    pipeline = DataPipeline()
    raise SystemExit(pipeline.run())
