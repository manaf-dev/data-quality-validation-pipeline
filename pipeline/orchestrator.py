"""Pipeline orchestration module.

This module executes the full data workflow from load to saved outputs.
"""

import os
from typing import Any, Dict, List

from pipeline.cleaning.cleaner import DataCleaner
from pipeline.masking.masker import PIIMasker
from pipeline.pii.pii_main import PIIDetector
from pipeline.pipeline_execution_report import build_pipeline_execution_report
from pipeline.profiling.profiler import DataProfiler
from pipeline.utils import (
    Config,
    get_timestamp,
    load_dataframe,
    save_dataframe,
    save_report,
    setup_logging,
)
from pipeline.validation.validator import DataValidator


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
        reports_dir: str = "reports",
        output_dir: str = "data/cleaned",
        dry_run: bool = False,
    ) -> int:
        """Execute full workflow and return process exit code."""

        timestamp = get_timestamp()
        output_cfg = self.config.get("pipeline.output", {})
        cleaned_path = os.path.join(
            output_dir,
            output_cfg.get("cleaned_filename", "customers_cleaned.csv"),
        )
        masked_path = os.path.join(
            output_dir,
            output_cfg.get("masked_filename", "customers_masked.csv"),
        )

        report_paths = {
            "data_quality": os.path.join(reports_dir, "data_quality_report.txt"),
            "validation_raw": os.path.join(reports_dir, "validation_results_raw.txt"),
            "validation_cleaned": os.path.join(
                reports_dir, "validation_results_cleaned.txt"
            ),
            "pii": os.path.join(reports_dir, "pii_detection_report.txt"),
            "cleaning": os.path.join(reports_dir, "cleaning_log.txt"),
            "masked_sample": os.path.join(reports_dir, "masked_sample.txt"),
            "pipeline_execution": os.path.join(
                reports_dir, "pipeline_execution_report.txt"
            ),
        }

        stages_results: List[Dict[str, Any]] = []
        status = "SUCCESS ✓"
        quality = "PASS"
        pii_risk = "MITIGATED (all masked)"
        input_rows = output_rows = 0

        try:
            # Load raw data
            self.logger.info("Stage LOAD: loading raw data")
            raw_df = load_dataframe(input_path)
            input_rows = len(raw_df)
            stages_results.append(
                {
                    "name": "LOAD",
                    "success": True,
                    "headline": f"Loaded {input_path}",
                    "details": [f"{len(raw_df)} rows, {len(raw_df.columns)} columns"],
                }
            )

            # Profiling raw data
            self.logger.info("Stage PROFILE: profiling raw data")
            self.profiler.profile(raw_df)
            if not dry_run:
                save_report(
                    self.profiler.generate_report(), report_paths["data_quality"]
                )
            stages_results.append(
                {
                    "name": "PROFILE",
                    "success": True,
                    "headline": "Profiled raw data quality",
                    "details": [],
                }
            )

            # Detect PII
            self.logger.info("Stage DETECT PII: scanning raw data")
            pii_results = self.pii_detector.detect(raw_df)
            if not dry_run:
                save_report(self.pii_detector.generate_report(), report_paths["pii"])

            detected = pii_results["detected_pii"]
            stages_results.append(
                {
                    "name": "DETECT PII",
                    "success": True,
                    "headline": "PII patterns identified",
                    "details": [
                        f"{detected['emails_found']['count']} email addresses",
                        f"{detected['phone_numbers_found']['count']} phone numbers",
                        f"{detected['addresses_found']['count']} addresses",
                        f"{detected['dates_of_birth_found']['count']} dates of birth",
                    ],
                }
            )

            # Validate raw data
            self.logger.info("Stage VALIDATE: validating raw data")
            pre_validation_results = self.validator.validate(raw_df)
            if not dry_run:
                save_report(
                    self.validator.generate_report(),
                    report_paths["validation_raw"],
                )
            stages_results.append(
                {
                    "name": "VALIDATE",
                    "success": pre_validation_results.get("failed_rows", 0) == 0,
                    "headline": (
                        "Validation passed"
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

            # Clean raw data
            self.logger.info("Stage CLEAN: cleaning raw data")
            cleaned_df = self.cleaner.clean(raw_df)
            output_rows = len(cleaned_df)
            if not dry_run:
                save_dataframe(cleaned_df, cleaned_path)
            clean_stats = self.cleaner.results.get("cleaning_stats", {})
            stages_results.append(
                {
                    "name": "CLEAN",
                    "success": True,
                    "headline": "Cleaned and normalized raw dataset",
                    "details": [
                        f"Normalized phone formats ({clean_stats.get('phone_rows_affected', 0)} rows)",
                        f"Normalized date formats ({clean_stats.get('date_rows_affected', 0)} rows)",
                        f"Fixed capitalization ({clean_stats.get('name_rows_affected', 0)} rows)",
                        f"Filled missing values ({sum(v.get('filled_rows', 0) for v in clean_stats.get('missing_value_actions', {}).values())} fields)",
                        f"Flagged invalid dates ({sum(v.get('invalid_rows', 0) for v in clean_stats.get('invalid_date_actions', {}).values())} rows)",
                    ],
                }
            )

            # Revalidate cleaned data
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
            passed = cleaned_validation_results.get("failed_rows", 0) == 0
            if not passed:
                quality = "FAIL"
            stages_results.append(
                {
                    "name": "REVALIDATE",
                    "success": passed,
                    "headline": (
                        "Passed schema validation after cleaning"
                        if passed
                        else "Validation still failing after cleaning"
                    ),
                    "details": [
                        f"customer_id: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'customer_id')}/{len(cleaned_df)} unique",
                        f"first_name: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'first_name')}/{len(cleaned_df)} non-null",
                        f"email: {len(cleaned_df) - _column_fail_count(cleaned_validation_results, 'email')}/{len(cleaned_df)} valid format",
                    ],
                }
            )

            if not passed and not bool(
                self.config.get("validation.on_failure.continue_pipeline", True)
            ):
                raise RuntimeError(
                    "Validation failed after cleaning and continue_pipeline=false"
                )

            # Mask cleaned data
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
            stages_results.append(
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
                stages_results.append(
                    {
                        "name": "SAVE",
                        "success": True,
                        "headline": "Saved datasets and reports",
                        "details": [cleaned_path, masked_path]
                        + list(report_paths.values()),
                    }
                )

        except Exception as exc:
            self.logger.exception("Pipeline execution failed")
            status = "FAILED ✗"
            quality = "FAIL"
            pii_risk = "UNKNOWN (pipeline interrupted)"
            stages_results.append(
                {
                    "name": "ERROR",
                    "success": False,
                    "headline": "Pipeline terminated due to error",
                    "details": [str(exc)],
                }
            )

        if not dry_run:
            execution_report = build_pipeline_execution_report(
                timestamp=timestamp,
                stages_results=stages_results,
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
            self.logger.info(
                "Dry-run enabled: skipped writing reports and output files"
            )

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


# if __name__ == "__main__":
#     pipeline = DataPipeline()
#     raise SystemExit(pipeline.run())
