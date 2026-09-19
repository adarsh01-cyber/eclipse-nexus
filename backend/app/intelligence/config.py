"""Document Intelligence configuration.

Central registry for document types, OCR provider settings, and
validation rules. All configurable values live here.

Layer 5 / Step 2 additions:
- ``OCR_PROVIDER`` modes: ``"auto"`` (default) tries real local OCR
  first and falls back to the deterministic mock only when the real
  file is unavailable. ``"mock"`` forces the Step 1 deterministic mock.
  ``"real"`` forces real local OCR and NEVER falls back.
- ``OCR_FIXTURES_DIR`` is the local directory the file resolver looks
  in for files referenced by ``documents.file_ref`` (``s3://bucket/key``
  style refs are mapped to ``<OCR_FIXTURES_DIR>/<key>``).
- ``OCR_LANG`` and ``OCR_DPI`` configure Tesseract.
- ``OCR_ALLOW_MOCK_FALLBACK`` controls whether the service falls back
  to the deterministic MockOCRProvider when real OCR is unavailable.
"""

from __future__ import annotations

from pathlib import Path

# Document types supported by the existing Document model.
# These match the seeded values in seed_layer1.py.
SUPPORTED_DOCUMENT_TYPES = frozenset(
    {
        "title_deed",
        "mutation_extract",
        "award_copy",
        "notice",
        "court_order",
        "mortgage_deed",
        "payment_receipt",
        "other",
    }
)

# ---------------------------------------------------------------------------
# OCR provider configuration (Layer 5 / Step 2)
# ---------------------------------------------------------------------------

# Provider mode:
#   "auto"  — try real local OCR first; fall back to mock when file is
#             missing/unreadable AND OCR_ALLOW_MOCK_FALLBACK is true.
#             If OCR_ALLOW_MOCK_FALLBACK is false, return an empty
#             "real-unavailable" result instead.
#   "real"  — always use real local OCR; never fall back. Returns an
#             empty "real-unavailable" result when the file is missing.
#   "mock"  — always use the deterministic MockOCRProvider (Step 1
#             behaviour). Useful for offline / deterministic tests.
OCR_PROVIDER = "auto"

# Local directory the file resolver looks in for documents referenced by
# ``documents.file_ref``. ``s3://bucket/key`` refs are mapped to
# ``<OCR_FIXTURES_DIR>/<key>`` and bare paths are used as-is.
#
# config.py is at <repo>/backend/app/intelligence/config.py, so
# parents[2] is <repo>/backend/ where the fixtures/ directory lives.
OCR_FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "documents"

# Tesseract language model. Default English.
OCR_LANG = "eng"

# DPI for rendering PDF pages to images when running OCR on scanned PDFs.
# 300 DPI is the standard recommendation for accurate OCR.
OCR_DPI = 300

# When True, the service falls back to the deterministic MockOCRProvider
# if real local OCR cannot read the file (missing/corrupt/unsupported).
# When False, the service returns an empty "real-unavailable" result.
OCR_ALLOW_MOCK_FALLBACK = True

# ---------------------------------------------------------------------------
# Validation status values (unchanged from Step 1)
# ---------------------------------------------------------------------------

VALIDATION_STATUSES = frozenset(
    {
        "valid",
        "invalid",
        "incomplete",
        "uncertain",
    }
)

# Minimum confidence threshold for "high confidence" extraction
HIGH_CONFIDENCE_THRESHOLD = 0.85

# ---------------------------------------------------------------------------
# Real-OCR provider names (returned in ExtractionResult.provider)
# ---------------------------------------------------------------------------

# Provider identifiers reported by the OCR layer. These are the ONLY
# values ``ExtractionResult.provider`` may take after Step 2.
PROVIDER_MOCK = "mock"
PROVIDER_MOCK_FALLBACK = "mock-fallback"
PROVIDER_PDF_TEXT = "pdf-text"
PROVIDER_TESSERACT = "tesseract"
PROVIDER_TEXT_FILE = "text-file"
PROVIDER_REAL_UNAVAILABLE = "real-unavailable"
