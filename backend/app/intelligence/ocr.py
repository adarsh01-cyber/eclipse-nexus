"""OCR provider interface + deterministic mock + real local provider.

The ``OCRProvider`` protocol defines the interface. All providers
return a 3-tuple ``(text, confidence, provider_name)``:

* ``text``           — the extracted text (may be empty)
* ``confidence``     — extraction confidence 0.0-1.0
* ``provider_name``  — a short identifier used in API responses
  (``"mock"``, ``"mock-fallback"``, ``"pdf-text"``, ``"tesseract"``,
  ``"text-file"``, ``"real-unavailable"``)

Providers implemented:

* ``MockOCRProvider`` — deterministic Step 1 mock. Generates
  document-type-aware synthetic text. No external dependencies.
  Preserved unchanged for backwards compatibility.

* ``LocalOCRProvider`` — REAL local OCR. Resolves the file_ref to a
  local file, then:
    - text-native PDFs  → pdfplumber/pymupdf text extraction
    - scanned PDFs      → render pages → Tesseract OCR
    - image files       → PIL + Tesseract OCR
    - text files        → direct read
  No external API keys. No SaaS. 100% local processing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import ClassVar, Protocol

from app.intelligence.config import (
    OCR_DPI,
    OCR_FIXTURES_DIR,
    OCR_LANG,
    PROVIDER_MOCK,
    PROVIDER_PDF_TEXT,
    PROVIDER_REAL_UNAVAILABLE,
    PROVIDER_TESSERACT,
    PROVIDER_TEXT_FILE,
)
from app.intelligence.file_resolver import resolve_file_ref


class OCRProvider(Protocol):
    """Protocol for OCR text extraction providers."""

    def extract_text(
        self,
        file_ref: str,
        mime_type: str | None,
        document_type: str,
    ) -> tuple[str, float, str]:
        """Extract text from a document.

        Args:
            file_ref: The object storage reference (e.g. s3://bucket/key.pdf)
            mime_type: MIME type of the document (e.g. application/pdf)
            document_type: The document type (title_deed, court_order, etc.)

        Returns:
            Tuple of (extracted_text, confidence 0.0-1.0, provider_name).
            provider_name is one of the PROVIDER_* constants in config.py.
        """
        ...


# ---------------------------------------------------------------------------
# MockOCRProvider — Step 1 deterministic mock, unchanged behaviour
# ---------------------------------------------------------------------------


class MockOCRProvider:
    """Deterministic mock OCR provider.

    Produces synthetic text based on the document type. The text is
    deterministic (same input → same output) so tests are reproducible.

    CRITICAL: This is a MOCK. It does NOT perform real OCR. It does
    NOT read actual file contents. It generates plausible text based
    on the document_type and file_ref. The generated text deliberately
    uses safe synthetic values and never contains raw Aadhaar/PAN.

    The provider reports ``provider_name="mock"`` so callers can
    distinguish real and mock extractions.
    """

    # Deterministic text templates per document type
    _TEMPLATES: ClassVar[dict[str, str]] = {
        "title_deed": (
            "TITLE DEED\n\n"
            "This document certifies the ownership of the parcel described herein.\n"
            "Owner Name: {owner_name}\n"
            "Survey Number: {parcel_id}\n"
            "Area: {area_ha} hectares\n"
            "Date of Registration: {date}\n"
            "Registration Number: REG-{parcel_id}-001\n"
            "Government ID: Present\n"
        ),
        "mutation_extract": (
            "MUTATION EXTRACT\n\n"
            "Mutation Number: MUT-{parcel_id}-001\n"
            "From Owner: Previous Owner\n"
            "To Owner: {owner_name}\n"
            "Mutation Type: Sale\n"
            "Mutation Date: {date}\n"
            "Document Reference: {file_ref}\n"
        ),
        "award_copy": (
            "LAND ACQUISITION AWARD\n\n"
            "Award Number: AWD-{parcel_id}-001\n"
            "Award Date: {date}\n"
            "Award Amount: Rs. {award_amount}\n"
            "Authority: Synthetic Land Acquisition Authority\n"
            "Parcel: {parcel_id}\n"
            "Status: Issued\n"
        ),
        "court_order": (
            "COURT ORDER\n\n"
            "Case Number: CIV-{parcel_id}-001\n"
            "Court: Synthetic District Court\n"
            "Date: {date}\n"
            "Status: Pending\n"
            "Summary: Boundary dispute involving parcel {parcel_id}.\n"
        ),
        "mortgage_deed": (
            "MORTGAGE DEED\n\n"
            "Mortgagor: {owner_name}\n"
            "Mortgagee: Synthetic Bank Alpha\n"
            "Mortgage Amount: Rs. {award_amount}\n"
            "Date: {date}\n"
            "Property: Parcel {parcel_id}\n"
        ),
        "payment_receipt": (
            "PAYMENT RECEIPT\n\n"
            "Payment Reference: PMT-{parcel_id}-001\n"
            "Payment Date: {date}\n"
            "Amount: Rs. {paid_amount}\n"
            "Mode: RTGS\n"
            "Status: Completed\n"
            "Parcel: {parcel_id}\n"
        ),
        "notice": (
            "OFFICIAL NOTICE\n\n"
            "Notice Number: NOT-{parcel_id}-001\n"
            "Date: {date}\n"
            "Subject: Land acquisition notice for parcel {parcel_id}\n"
            "Issued by: Synthetic Revenue Authority\n"
        ),
        "other": (
            "DOCUMENT\n\n" "Reference: {file_ref}\n" "Type: Other\n" "Date: {date}\n"
        ),
    }

    def extract_text(
        self,
        file_ref: str,
        mime_type: str | None,
        document_type: str,
    ) -> tuple[str, float, str]:
        """Extract deterministic mock text.

        Returns ``(text, confidence, provider_name)``. Confidence is 0.9
        for known document types and 0.5 for unknown. ``provider_name``
        is always ``"mock"``.
        """
        parcel_match = re.search(r"PARC\d+", file_ref)
        parcel_id = parcel_match.group(0) if parcel_match else "UNKNOWN"

        template = self._TEMPLATES.get(document_type, self._TEMPLATES["other"])
        text = template.format(
            owner_name="Test Owner",
            parcel_id=parcel_id,
            area_ha="2.50",
            date="2024-01-15",
            award_amount="500000.00",
            paid_amount="450000.00",
            file_ref=file_ref,
        )

        confidence = 0.9 if document_type in self._TEMPLATES else 0.5
        return text, confidence, PROVIDER_MOCK


# ---------------------------------------------------------------------------
# LocalOCRProvider — REAL local OCR (Layer 5 / Step 2)
# ---------------------------------------------------------------------------


class LocalOCRProvider:
    """Real local OCR provider.

    Resolves ``file_ref`` to a local file and extracts text using:

    1. **Text-native PDFs** — ``pdfplumber`` first (best layout-aware
       text extraction), then ``pymupdf`` as a fallback. High
       confidence (0.95) because the text is embedded in the file.
    2. **Scanned / image-only PDFs** — render pages to PNG via
       ``pymupdf`` at ``OCR_DPI`` and run ``pytesseract`` on each
       page. Confidence 0.80 because OCR is imperfect.
    3. **Standalone images** (PNG/JPEG/TIFF/BMP/WebP) — ``PIL`` +
       ``pytesseract``. Confidence 0.85.
    4. **Plain text files** (.txt, .csv, .json) — direct read.
       Confidence 0.99.

    If the file is missing, unreadable, or unsupported, returns
    ``("", 0.0, "real-unavailable")`` — never raises.

    CRITICAL: This provider does NOT fabricate text. If it cannot
    read the file, it returns an empty result. The service layer
    decides whether to fall back to the MockOCRProvider.
    """

    # MIME types we can handle directly
    _PDF_MIMES = frozenset({"application/pdf", "application/x-pdf"})
    _IMAGE_MIMES = frozenset(
        {
            "image/png",
            "image/jpeg",
            "image/jpg",
            "image/tiff",
            "image/bmp",
            "image/webp",
            "image/gif",
        }
    )
    _TEXT_MIMES = frozenset(
        {
            "text/plain",
            "text/csv",
            "application/json",
            "text/markdown",
        }
    )

    def __init__(
        self,
        fixtures_dir: Path | None = None,
        lang: str | None = None,
        dpi: int | None = None,
    ):
        self._fixtures_dir = (
            fixtures_dir if fixtures_dir is not None else OCR_FIXTURES_DIR
        )
        self._lang = lang if lang is not None else OCR_LANG
        self._dpi = dpi if dpi is not None else OCR_DPI

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract_text(
        self,
        file_ref: str,
        mime_type: str | None,
        document_type: str,
    ) -> tuple[str, float, str]:
        """Extract text from a real local file.

        Returns ``(text, confidence, provider_name)``. When the file
        is missing/unreadable/unsupported, returns
        ``("", 0.0, "real-unavailable")``.
        """
        path = resolve_file_ref(file_ref, base_dir=self._fixtures_dir)
        if path is None:
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        # Determine effective mime type from extension if not provided.
        effective_mime = mime_type or self._guess_mime(path)

        try:
            if effective_mime in self._PDF_MIMES or path.suffix.lower() == ".pdf":
                return self._extract_pdf(path)
            if effective_mime in self._IMAGE_MIMES or self._is_image_ext(path):
                return self._extract_image(path)
            if effective_mime in self._TEXT_MIMES or self._is_text_ext(path):
                return self._extract_text_file(path)
        except Exception:  # noqa: BLE001 — never crash the API
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        # Unsupported mime/extension
        return "", 0.0, PROVIDER_REAL_UNAVAILABLE

    # ------------------------------------------------------------------
    # Per-format extractors
    # ------------------------------------------------------------------

    def _extract_pdf(self, path: Path) -> tuple[str, float, str]:
        """Extract text from a PDF.

        Strategy:
        1. Try pdfplumber (layout-aware text extraction).
        2. If that yields no text, try pymupdf.
        3. If still no text, the PDF is scanned — render pages to
           images via pymupdf and OCR each page via pytesseract.
        """
        text = ""
        # 1. pdfplumber
        try:
            import pdfplumber  # local import — soft dep

            with pdfplumber.open(str(path)) as pdf:
                pages_text: list[str] = []
                for page in pdf.pages:
                    try:
                        page_text = page.extract_text() or ""
                    except Exception:  # noqa: BLE001
                        page_text = ""
                    pages_text.append(page_text)
                text = "\n\n".join(p for p in pages_text if p.strip())
            if text.strip():
                return text, 0.95, PROVIDER_PDF_TEXT
        except ImportError:
            pass
        except Exception:  # noqa: BLE001, S110 — corrupt PDF, etc.
            pass

        # 2. pymupdf fallback for text-native PDFs
        try:
            import fitz  # type: ignore[import-untyped]

            doc = fitz.open(str(path))
            pages_text = []
            for page in doc:
                try:
                    page_text = page.get_text("text") or ""
                except Exception:  # noqa: BLE001
                    page_text = ""
                pages_text.append(page_text)
            doc.close()
            text = "\n\n".join(p for p in pages_text if p.strip())
            if text.strip():
                return text, 0.95, PROVIDER_PDF_TEXT
        except ImportError:
            pass
        except Exception:  # noqa: BLE001, S110
            pass

        # 3. Scanned PDF — render pages and OCR each
        return self._ocr_pdf_pages(path)

    def _ocr_pdf_pages(self, path: Path) -> tuple[str, float, str]:
        """Render each PDF page as an image and run Tesseract OCR."""
        try:
            import fitz  # type: ignore[import-untyped]
            import pytesseract  # type: ignore[import-untyped]
            from PIL import Image
        except ImportError:
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        try:
            doc = fitz.open(str(path))
        except Exception:  # noqa: BLE001
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        pages_text: list[str] = []
        try:
            zoom = self._dpi / 72.0  # 72 is the default PDF DPI
            matrix = fitz.Matrix(zoom, zoom)
            for page in doc:
                try:
                    pix = page.get_pixmap(matrix=matrix)
                    img_bytes = pix.tobytes("png")
                    from io import BytesIO

                    img = Image.open(BytesIO(img_bytes))
                    page_text = pytesseract.image_to_string(img, lang=self._lang)
                    pages_text.append(page_text)
                except Exception:  # noqa: BLE001, S112 — skip a bad page
                    continue
        finally:
            doc.close()

        text = "\n\n".join(p for p in pages_text if p.strip())
        if not text.strip():
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE
        return text, 0.80, PROVIDER_TESSERACT

    def _extract_image(self, path: Path) -> tuple[str, float, str]:
        """OCR a standalone image file via Tesseract."""
        try:
            import pytesseract  # type: ignore[import-untyped]
            from PIL import Image
        except ImportError:
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        try:
            img = Image.open(str(path))
            text = pytesseract.image_to_string(img, lang=self._lang)
        except Exception:  # noqa: BLE001 — corrupt image
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE

        if not text.strip():
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE
        return text, 0.85, PROVIDER_TESSERACT

    def _extract_text_file(self, path: Path) -> tuple[str, float, str]:
        """Read a plain text file."""
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE
        if not text.strip():
            return "", 0.0, PROVIDER_REAL_UNAVAILABLE
        return text, 0.99, PROVIDER_TEXT_FILE

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _guess_mime(path: Path) -> str:
        """Best-effort MIME guess from extension."""
        ext = path.suffix.lower()
        return {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".tif": "image/tiff",
            ".tiff": "image/tiff",
            ".bmp": "image/bmp",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".txt": "text/plain",
            ".csv": "text/csv",
            ".json": "application/json",
            ".md": "text/markdown",
        }.get(ext, "application/octet-stream")

    @staticmethod
    def _is_image_ext(path: Path) -> bool:
        return path.suffix.lower() in {
            ".png",
            ".jpg",
            ".jpeg",
            ".tif",
            ".tiff",
            ".bmp",
            ".webp",
            ".gif",
        }

    @staticmethod
    def _is_text_ext(path: Path) -> bool:
        return path.suffix.lower() in {".txt", ".csv", ".json", ".md"}
