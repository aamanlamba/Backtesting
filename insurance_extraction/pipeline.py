"""
End-to-end insurance extraction pipeline.

Orchestrates: document loading → LLM extraction → Databricks publishing.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from .config import Config
from .extractor import PolicyExtractor
from .databricks_publisher import DatabricksPublisher
from .models import ExtractionResult

logger = logging.getLogger(__name__)


class InsuranceExtractionPipeline:
    """
    High-level pipeline: load docs → extract with Claude → publish to Databricks.

    Example
    -------
    pipeline = InsuranceExtractionPipeline.from_env()
    pipeline.setup()                          # create tables if needed
    result = pipeline.process_file("policy.pdf")
    results = pipeline.process_directory("./policies/")
    """

    def __init__(self, config: Config) -> None:
        self._config = config
        self._extractor = PolicyExtractor(
            api_key=config.anthropic_api_key,
            model=config.claude_model,
        )
        self._publisher = DatabricksPublisher(
            host=config.databricks_host,
            token=config.databricks_token,
            http_path=config.databricks_http_path,
            catalog=config.databricks_catalog,
            schema=config.databricks_schema,
            table=config.databricks_table,
        )

    @classmethod
    def from_env(cls) -> "InsuranceExtractionPipeline":
        """Create pipeline from environment variables."""
        config = Config.from_env()
        config.validate()
        return cls(config)

    # ── Setup ─────────────────────────────────────────────────────────────────

    def setup(self) -> None:
        """Ensure Databricks tables exist. Call once before first publish."""
        self._publisher.ensure_tables()

    # ── Processing ────────────────────────────────────────────────────────────

    def process_file(self, path: str | Path) -> ExtractionResult:
        """Extract and publish a single document. Returns the ExtractionResult."""
        path = Path(path)
        logger.info("Processing %s", path.name)

        result = self._extractor.extract(path)
        extraction_id = self._publisher.publish(result)

        logger.info(
            "Done: %s → extraction_id=%s  confidence=%.2f  tokens=%d+%d",
            path.name,
            extraction_id,
            result.metadata.confidence_score,
            result.input_tokens,
            result.output_tokens,
        )
        return result

    def process_directory(
        self,
        directory: str | Path,
        glob: str = "**/*",
        delay_seconds: float = 0.5,
    ) -> list[ExtractionResult]:
        """
        Process all supported documents in a directory.

        Parameters
        ----------
        directory : str | Path
            Root directory to scan.
        glob : str
            Glob pattern relative to directory (default matches all files recursively).
        delay_seconds : float
            Pause between documents to avoid rate-limit spikes.
        """
        from .document_loader import DocumentLoader

        directory = Path(directory)
        supported_exts = (
            DocumentLoader.SUPPORTED_PDF_EXTENSIONS
            | DocumentLoader.SUPPORTED_TEXT_EXTENSIONS
            | DocumentLoader.SUPPORTED_IMAGE_EXTENSIONS
        )

        files = [p for p in directory.glob(glob) if p.suffix.lower() in supported_exts]
        logger.info("Found %d documents to process in %s", len(files), directory)

        results: list[ExtractionResult] = []
        for i, file_path in enumerate(files, 1):
            logger.info("[%d/%d] %s", i, len(files), file_path.name)
            try:
                result = self.process_file(file_path)
                results.append(result)
            except Exception as exc:
                logger.error("Failed to process %s: %s", file_path.name, exc)

            if delay_seconds > 0 and i < len(files):
                time.sleep(delay_seconds)

        logger.info(
            "Completed: %d/%d documents processed successfully",
            len(results), len(files),
        )
        return results

    def process_text(self, text: str, label: str = "inline") -> ExtractionResult:
        """Extract and publish from a raw text string."""
        result = self._extractor.extract_from_text(text, source_label=label)
        self._publisher.publish(result)
        return result

    # ── Query helpers ─────────────────────────────────────────────────────────

    def lookup_policy(self, policy_number: str) -> list[dict]:
        """Query Databricks for all extractions matching a policy number."""
        return self._publisher.query_by_policy_number(policy_number)
