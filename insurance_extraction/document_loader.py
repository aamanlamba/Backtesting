"""Load insurance policy documents from PDF, text, or image files."""

from __future__ import annotations

import base64
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class DocumentLoader:
    """Extracts raw text (and optionally image bytes) from policy documents."""

    SUPPORTED_TEXT_EXTENSIONS = {".txt", ".md", ".json", ".xml", ".html"}
    SUPPORTED_PDF_EXTENSIONS = {".pdf"}
    SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

    def load(self, path: str | Path) -> dict:
        """
        Load a document and return a dict with keys:
          - text: str | None        (extracted text)
          - images: list[dict]      (list of {media_type, data} base64 dicts for vision)
          - page_count: int | None
          - file_name: str
        """
        path = Path(path)
        ext = path.suffix.lower()

        if ext in self.SUPPORTED_PDF_EXTENSIONS:
            return self._load_pdf(path)
        elif ext in self.SUPPORTED_TEXT_EXTENSIONS:
            return self._load_text(path)
        elif ext in self.SUPPORTED_IMAGE_EXTENSIONS:
            return self._load_image(path)
        else:
            raise ValueError(f"Unsupported file type: {ext}. Supported: PDF, TXT, PNG/JPG/WEBP")

    # ── Loaders ──────────────────────────────────────────────────────────────

    def _load_text(self, path: Path) -> dict:
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"text": text, "images": [], "page_count": None, "file_name": path.name}

    def _load_pdf(self, path: Path) -> dict:
        try:
            import pdfplumber  # type: ignore
        except ImportError:
            raise ImportError(
                "pdfplumber is required for PDF parsing. Install with: pip install pdfplumber"
            )

        pages_text: list[str] = []
        with pdfplumber.open(path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                text = page.extract_text() or ""
                pages_text.append(text)

        combined = "\n\n--- PAGE BREAK ---\n\n".join(pages_text)
        logger.debug("Extracted %d chars from %d pages in %s", len(combined), page_count, path.name)
        return {
            "text": combined,
            "images": [],
            "page_count": page_count,
            "file_name": path.name,
        }

    def _load_image(self, path: Path) -> dict:
        ext_to_mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }
        media_type = ext_to_mime[path.suffix.lower()]
        data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
        return {
            "text": None,
            "images": [{"media_type": media_type, "data": data}],
            "page_count": 1,
            "file_name": path.name,
        }
