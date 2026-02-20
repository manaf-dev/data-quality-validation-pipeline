# Data Quality, Validation, and PII Masking Pipeline

Automated data engineering pipeline for profiling, validating, cleaning, and masking customer data before downstream sharing.

## Project Overview

This project processes a raw customer CSV and produces:
- quality diagnostics
- validation results (before and after cleaning)
- cleaned dataset
- masked dataset safe for analytics
- execution audit report

The pipeline is configuration-driven (`config/pipeline_config.yaml`) and built for reproducibility, auditability, and deterministic outputs.

## Core Features

- Schema-based profiling of raw input data quality
- Regex and policy-based PII detection
- Pandera-based validation with row-level failure capture
- Config-driven cleaning transforms (phone/date/name/email/missing values)
- Revalidation after cleaning
- Config-driven masking strategies for PII fields
- Text report generation for each stage
- Structured logging to file and console
- CLI runner with `--dry-run` support

## Tech Stack

- Python 3.11+ (project currently configured as `>=3.14` in `pyproject.toml`)
- `pandas` for tabular processing
- `pandera` for schema and rule validation (`src/pipeline/validator.py`, `src/pipeline/validation/checks.py`)
- `pyyaml` for configuration
- `pytest` for tests

## Why Pandera For Validation

Pandera was chosen because it is the best fit for this project's architecture and goals:
- Native fit for `pandas` DataFrames, which are the pipeline's core data structure.
- Supports declarative, schema-driven checks (types, ranges, patterns, allowed values, uniqueness).
- Supports lazy validation, so multiple failures are collected in one run for audit-friendly reporting.
- Integrates cleanly with the existing modular validator design and text-report outputs.

Compared to alternatives:
- Great Expectations is powerful but heavier for this scope and setup.
- Pydantic is excellent for object/API payload validation, but less natural for table-wide DataFrame validation.

## Repository Structure

```text
.
├── config/
│   └── pipeline_config.yaml
├── data/
│   ├── raw/
│   ├── cleaned/
│   └── masked/
├── logs/
├── reports/
├── run_pipeline.py
├── src/
│   └── pipeline/
│       ├── orchestrator.py
│       ├── utils.py
│       ├── profiler.py
│       ├── profiling/
│       │   ├── analyzers.py
│       │   ├── common.py
│       │   ├── issues.py
│       │   └── report_builder.py
│       ├── pii_detector.py
│       ├── pii/
│       │   ├── detector.py
│       │   └── report_builder.py
│       ├── validator.py
│       ├── validation/
│       │   ├── checks.py
│       │   └── report_builder.py
│       ├── cleaner.py
│       ├── cleaning/
│       │   ├── transformers.py
│       │   └── report_builder.py
│       ├── masker.py
│       ├── masking/
│       │   ├── transformers.py
│       │   └── report_builder.py
│       └── pipeline_execution_report.py
└── tests/
```

## Pipeline Flow

The orchestrator runs stages in this order:

1. `LOAD`
2. `PROFILE`
3. `DETECT PII`
4. `VALIDATE` (raw)
5. `CLEAN`
6. `REVALIDATE` (cleaned)
7. `MASK`
8. `SAVE` (skipped in `--dry-run`)

If revalidation fails and `validation.on_failure.continue_pipeline` is `false`, execution stops with a non-zero exit code.

## Input Schema (Expected)

Columns expected in the input CSV:
- `customer_id`
- `first_name`
- `last_name`
- `email`
- `phone`
- `date_of_birth`
- `address`
- `income`
- `account_status`
- `created_date`

Validation and masking behavior are controlled by `config/pipeline_config.yaml`.

## Setup

### 1. Create environment

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

Using `uv` (recommended if available):

```bash
uv sync
```

Or with `pip`:

```bash
pip install -e .
pip install pytest
```

## How to Run

### Standard run

```bash
python run_pipeline.py --input data/raw/customers_raw.csv
```

### Custom report/output directories

```bash
python run_pipeline.py \
  --input data/raw/customers_raw.csv \
  --reports-dir reports/run_001 \
  --output-dir data/cleaned/run_001
```

### Dry run (no files written)

```bash
python run_pipeline.py --input data/raw/customers_raw.csv --dry-run
```

### Custom config path

```bash
python run_pipeline.py \
  --input data/raw/customers_raw.csv \
  --config config/pipeline_config.yaml
```

## Outputs

### Datasets

- `customers_cleaned.csv`
- `customers_masked.csv`

### Reports

- `data_quality_report.txt`
- `pii_detection_report.txt`
- `validation_results_raw.txt`
- `validation_results_cleaned.txt`
- `cleaning_log.txt`
- `masked_sample.txt`
- `pipeline_execution_report.txt`

## Configuration Notes

`config/pipeline_config.yaml` controls:
- schema constraints (types, nullability, ranges, allowed values)
- cleaning strategies (normalization, imputation)
- masking strategies per column
- validation failure behavior
- pipeline output names
- logging level and destination

Keep configuration values explicit and deterministic. Avoid undocumented ad-hoc transformations in code.

## My Cleaning Strategy

I handle missing values through config-driven imputation so the pipeline behavior stays predictable across runs. For invalid dates in `date_of_birth` and `created_date`, I flag the affected rows (`*_invalid_flag`) and impute them with `[UNKNOWN]` instead of dropping records. I chose this to preserve row-level continuity for downstream processing while still making data quality issues explicit and auditable.

## Testing

Run tests with:

```bash
pytest -q
```

Tests are intentionally data-file independent:
- `tests/conftest.py` provides a deterministic in-memory `raw_df` fixture.
- Unit tests do not require `data/raw/customers_raw.csv` to run.

Focus tests on:
- validation checks (row attribution and column failures)
- cleaning transformations and missing-value handling
- masking strategy correctness
- pipeline stage behavior (including dry-run)

## Operational Notes

- Logs are written to `logs/` with timestamped filenames.
- Reports are plain text for easy audit and review.
- Pipeline returns exit code `0` on success, `1` on failure.

