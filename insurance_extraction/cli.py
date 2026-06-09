"""CLI for the insurance extraction pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        level=level,
        stream=sys.stderr,
    )


def cmd_extract(args: argparse.Namespace) -> None:
    """Extract from file(s) and optionally publish to Databricks."""
    from .extractor import PolicyExtractor
    from .config import Config

    config = Config.from_env()
    extractor = PolicyExtractor(api_key=config.anthropic_api_key, model=config.claude_model)

    paths = [Path(p) for p in args.files]
    results = []

    for path in paths:
        logging.getLogger(__name__).info("Extracting %s ...", path.name)
        result = extractor.extract(path)
        results.append(result)

        if args.publish:
            config.validate()
            from .databricks_publisher import DatabricksPublisher
            publisher = DatabricksPublisher(
                host=config.databricks_host,
                token=config.databricks_token,
                http_path=config.databricks_http_path,
                catalog=config.databricks_catalog,
                schema=config.databricks_schema,
                table=config.databricks_table,
            )
            publisher.ensure_tables()
            extraction_id = publisher.publish(result)
            print(f"Published: {path.name} → extraction_id={extraction_id}", file=sys.stderr)

    output = [r.model_dump() for r in results]
    print(json.dumps(output, indent=2, default=str))


def cmd_run_pipeline(args: argparse.Namespace) -> None:
    """Run the full pipeline against a directory."""
    from .pipeline import InsuranceExtractionPipeline

    pipeline = InsuranceExtractionPipeline.from_env()
    pipeline.setup()

    if args.dir:
        results = pipeline.process_directory(args.dir, delay_seconds=args.delay)
        print(f"Processed {len(results)} documents.", file=sys.stderr)
    elif args.file:
        result = pipeline.process_file(args.file)
        print(json.dumps(result.model_dump(), indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="insurance_extraction",
        description="Extract structured metadata from insurance documents and publish to Databricks.",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    # extract sub-command
    p_extract = sub.add_parser("extract", help="Extract from one or more files")
    p_extract.add_argument("files", nargs="+", help="Document paths (PDF, TXT, PNG, JPG)")
    p_extract.add_argument(
        "--publish", action="store_true",
        help="Also publish to Databricks (requires DATABRICKS_* env vars)"
    )
    p_extract.set_defaults(func=cmd_extract)

    # pipeline sub-command
    p_pipeline = sub.add_parser("pipeline", help="Run full pipeline")
    group = p_pipeline.add_mutually_exclusive_group(required=True)
    group.add_argument("--dir", help="Directory of documents to process")
    group.add_argument("--file", help="Single file to process")
    p_pipeline.add_argument("--delay", type=float, default=0.5, help="Seconds between docs")
    p_pipeline.set_defaults(func=cmd_run_pipeline)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    _setup_logging(args.verbose)
    args.func(args)


if __name__ == "__main__":
    main()
