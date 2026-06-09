"""
Extract structured metadata from insurance policy documents using Claude.

Uses client.messages.parse() with Pydantic models for guaranteed structured output.
"""

from __future__ import annotations

import logging
from pathlib import Path

import anthropic

from .document_loader import DocumentLoader
from .models import ExtractionResult, PolicyMetadata

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an expert insurance document analyst specializing in extracting
structured data from insurance policy documents, certificates of insurance, declarations pages,
and endorsements.

Your task is to extract every piece of identifiable information from the provided document,
with particular focus on:
- All addresses (insured, insurer, property, agent, additional insured, loss payee)
- Policy identifiers and dates
- Coverage details and financial amounts
- All named parties

Rules:
- Extract data verbatim where possible; normalize dates to ISO 8601 when unambiguous
- Set fields to null when information is absent — never fabricate data
- The all_addresses list must include EVERY distinct address found in the document
- Assign a confidence_score: 1.0 = complete and unambiguous, 0.0 = very poor quality
- Record any extraction caveats in extraction_notes"""


class PolicyExtractor:
    """
    Extracts PolicyMetadata from insurance documents using Claude structured outputs.

    Example
    -------
    extractor = PolicyExtractor()
    result = extractor.extract("policy.pdf")
    print(result.metadata.policy_number)
    """

    DEFAULT_MODEL = "claude-opus-4-8"

    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
    ) -> None:
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._loader = DocumentLoader()

    # ── Public API ────────────────────────────────────────────────────────────

    def extract(self, path: str | Path) -> ExtractionResult:
        """Extract structured metadata from a single document file."""
        path = Path(path)
        doc = self._loader.load(path)
        messages = self._build_messages(doc)

        logger.info("Extracting metadata from %s using %s", path.name, self._model)

        response = self._client.messages.parse(
            model=self._model,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=messages,
            output_format=PolicyMetadata,
        )

        metadata: PolicyMetadata = response.parsed_output
        usage = response.usage

        return ExtractionResult(
            source_file=str(path),
            source_page_count=doc.get("page_count"),
            model_used=self._model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            metadata=metadata,
        )

    def extract_from_text(self, text: str, source_label: str = "inline_text") -> ExtractionResult:
        """Extract metadata from a raw text string (no file needed)."""
        doc = {"text": text, "images": [], "page_count": None, "file_name": source_label}
        messages = self._build_messages(doc)

        response = self._client.messages.parse(
            model=self._model,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=messages,
            output_format=PolicyMetadata,
        )

        metadata: PolicyMetadata = response.parsed_output
        usage = response.usage

        return ExtractionResult(
            source_file=source_label,
            source_page_count=None,
            model_used=self._model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            metadata=metadata,
        )

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _build_messages(self, doc: dict) -> list[dict]:
        """Build the messages array from a loaded document."""
        content: list[dict] = []

        if doc.get("images"):
            for img in doc["images"]:
                content.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": img["media_type"],
                        "data": img["data"],
                    },
                })

        if doc.get("text"):
            # Prefix with document label so the model knows the context
            label = doc.get("file_name", "document")
            content.append({
                "type": "text",
                "text": f"Insurance policy document: {label}\n\n{doc['text']}",
            })

        if not content:
            raise ValueError("Document has neither text nor image content to extract from.")

        return [{"role": "user", "content": content}]
