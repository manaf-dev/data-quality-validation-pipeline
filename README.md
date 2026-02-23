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

## Repository Structure

```text
.
|-- config/
|   `-- pipeline_config.yaml
|-- data/
|   |-- raw/
|   |-- cleaned/
|   `-- masked/
|-- logs/
|-- reports/
|-- pipeline/
|   |-- __init__.py
|   |-- orchestrator.py
|   |-- pipeline_execution_report.py
|   |-- utils.py
|   |-- cleaning/
|   |   |-- cleaner.py
|   |   |-- report_builder.py
|   |   `-- transformers.py
|   |-- masking/
|   |   |-- masker.py
|   |   |-- report_builder.py
|   |   `-- transformers.py
|   |-- pii/
|   |   |-- detector.py
|   |   |-- pii_main.py
|   |   `-- report_builder.py
|   |-- profiling/
|   |   |-- analyzers.py
|   |   |-- common.py
|   |   |-- issues.py
|   |   |-- profiler.py
|   |   `-- report_builder.py
|   `-- validation/
|       |-- checks.py
|       |-- report_builder.py
|       `-- validator.py
|-- tests/
|-- run_pipeline.py
`-- pyproject.toml
```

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

- Python `>=3.14` (from `pyproject.toml`)
- `pandas` for tabular processing
- `pandera` for schema and rule validation (`pipeline/validation/validator.py`, `pipeline/validation/checks.py`)
- `pyyaml` for configuration
- `pytest` for tests

## Why Pandera For Validation

Pandera was chosen because it is the best fit for this project's architecture and goals:
- Native fit for `pandas` DataFrames, which are the pipeline's core data structure.
- Supports declarative, schema-driven checks (types, ranges, patterns, allowed values, uniqueness).
- Supports lazy validation, so multiple failures are collected in one run for audit-friendly reporting.
- Integrates cleanly with the modular validator design and text-report outputs.

Compared to alternatives:
- Great Expectations is powerful but currently has compatibility issues in this project's Python 3.14 environment.
- Pydantic is excellent for object/API payload validation, but less natural for table-wide DataFrame validation.

## Setup

### 1. Create environment

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

Using `uv` (recommended):

```bash
uv sync
```

Or with `pip`:

```bash
pip install -e .
pip install pytest
```

## Configuration

`config/pipeline_config.yaml` controls:
- schema constraints (types, nullability, ranges, allowed values)
- cleaning strategies (normalization, imputation)
- masking strategies per column
- validation failure behavior
- pipeline stage order
- pipeline output names
- logging level and destination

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

## How to Run

### Standard run

```bash
python run_pipeline.py
```

This uses defaults from `pipeline.orchestrator.DataPipeline.run()`:
- input: `data/raw/customers_raw.csv`
- reports dir: `reports`
- output dir: `data/cleaned`

### Dry run (no files written)

```bash
python run_pipeline.py --dry-run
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

## My Cleaning Strategy

I handle missing values through config-driven imputation so pipeline behavior stays predictable across runs. For invalid dates in `date_of_birth` and `created_date`, affected rows are flagged and imputed with `[UNKNOWN]` instead of dropping records. This preserves row-level continuity for downstream processing while keeping data quality issues explicit and auditable.

## Testing

Run tests with:

```bash
pytest -q
```

Tests are intentionally data-file independent:
- `tests/conftest.py` provides a deterministic in-memory `raw_df` fixture.
- Unit tests do not require `data/raw/customers_raw.csv`.

Focus tests on:
- validation checks (row attribution and column failures)
- cleaning transformations and missing-value handling
- masking strategy correctness
- pipeline stage behavior (including dry-run)

## Operational Notes

- Logs are written to `logs/` with timestamped filenames.
- Reports are plain text for easy audit and review.
- Pipeline returns exit code `0` on success, `1` on failure.
