"""Tests for DocumentLoader — no API calls needed."""

import pytest
from pathlib import Path

from insurance_extraction.document_loader import DocumentLoader

SAMPLE = Path(__file__).parent.parent / "samples" / "sample_policy.txt"


class TestDocumentLoader:
    def setup_method(self):
        self.loader = DocumentLoader()

    def test_load_text_file(self):
        doc = self.loader.load(SAMPLE)
        assert doc["file_name"] == "sample_policy.txt"
        assert "CGL-2024-00789-TX" in doc["text"]
        assert doc["page_count"] is None
        assert doc["images"] == []

    def test_unsupported_extension(self):
        with pytest.raises(ValueError, match="Unsupported file type"):
            self.loader.load("document.docx")

    def test_text_extension_set(self):
        assert ".txt" in DocumentLoader.SUPPORTED_TEXT_EXTENSIONS
        assert ".pdf" in DocumentLoader.SUPPORTED_PDF_EXTENSIONS
        assert ".png" in DocumentLoader.SUPPORTED_IMAGE_EXTENSIONS
