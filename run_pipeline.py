"""CLI runner for the data quality pipeline."""

import argparse
import os
import sys

from src.pipeline.orchestrator import DataPipeline


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for pipeline execution."""
    parser = argparse.ArgumentParser(description="Run the data quality pipeline.")
    parser.add_argument(
        "--input",
        required=True,
        help="Path to input raw CSV file.",
    )
    parser.add_argument(
        "--reports-dir",
        default="reports",
        help="Optional output directory for generated report text files.",
    )
    parser.add_argument(
        "--output-dir",
        default="data/cleaned",
        help="Optional output directory for cleaned and masked CSV files.",
    )
    parser.add_argument(
        "--config",
        default="config/pipeline_config.yaml",
        help="Path to pipeline configuration file.",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run mode. Do not write output files.",
    )

    return parser.parse_args()


def main() -> int:
    """Run pipeline with CLI-provided arguments and return exit code."""
    args = parse_args()
    # Validate input file exists
    if not os.path.exists(args.input):
        print(f"Error: Input file not found: {args.input}")
        sys.exit(1)

    # Validate config file exists
    if not os.path.exists(args.config):
        print(f"Error: Config file not found: {args.config}")
        sys.exit(1)

    if not args.dry_run:
        if args.reports_dir:
            os.makedirs(args.reports_dir, exist_ok=True)
        if args.output_dir:
            os.makedirs(args.output_dir, exist_ok=True)

    pipeline = DataPipeline(config_path=args.config)
    return pipeline.run(
        input_path=args.input,
        reports_dir=args.reports_dir,
        output_dir=args.output_dir,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
