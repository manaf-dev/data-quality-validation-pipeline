"""CLI runner for the data quality pipeline."""

import argparse

from pipeline.orchestrator import DataPipeline


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for pipeline execution."""
    parser = argparse.ArgumentParser(description="Run the data quality pipeline.")

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run mode. Do not write output files.",
    )

    return parser.parse_args()


def main() -> int:
    """Run pipeline with CLI-provided arguments and return exit code."""
    args = parse_args()

    pipeline = DataPipeline()
    return pipeline.run(
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
