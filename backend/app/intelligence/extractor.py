"""Field extraction — parse structured fields from OCR text.

Each document type has a set of expected fields. The extractor uses
deterministic regex-based parsing to find field values in the text.

Layer 5 / Step 2 enhancements:
- Multiple alternative regex patterns per field (real-world Indian
  land documents use many label variations: "Owner Name:", "Name of
  Owner:", "Owner:", etc.).
- Per-field confidence:
    0.95 — exact label match (e.g. "Owner Name: Ramesh Kumar")
    0.80 — alternate label match (e.g. "Owner: Ramesh Kumar")
    0.60 — fuzzy/inferred match
    0.00 — field not found
- Page-aware provenance: when the text was extracted with page
  separators (``\\n\\n`` between pages), the extractor records which
  page the field was found on. Otherwise ``page=None``.
- Privacy: government IDs are detected as a boolean flag only —
  the raw Aadhaar/PAN string is never stored in ``field_value``.

CRITICAL: This module does NOT fabricate data. It only extracts
values that are actually present in the OCR text. If a field is not
found, it returns None with confidence 0.0.
"""

from __future__ import annotations

import re

from app.intelligence.models import ExtractedField

# ---------------------------------------------------------------------------
# Field definitions per document type
# Each field: (field_name, list of (regex_pattern, value_group_index, confidence))
# Patterns are tried in order; the first match wins. This lets us support
# multiple real-world label variations (e.g. "Owner Name:" vs "Owner:" vs
# "Name of Owner:").
# ---------------------------------------------------------------------------

# NOTE on page numbers:
# The OCR provider protocol returns plain text without reliable page
# boundaries. Tesseract uses ``\n\n`` as a paragraph separator, and
# pdfplumber joins pages with ``\n\n`` — but we cannot distinguish the
# two from the text alone. To avoid fabricating page numbers, the
# extractor always returns ``page=None``. A future protocol extension
# could expose per-page text — at which point ``page`` could be
# populated truthfully.


# A field pattern: (regex, value_group, confidence)
_FieldPattern = tuple[str, int, float]

_FIELD_DEFINITIONS: dict[str, list[tuple[str, list[_FieldPattern]]]] = {
    "title_deed": [
        (
            "owner_name",
            [
                (r"Owner Name:\s*(.+)", 1, 0.95),
                (r"Name of Owner:\s*(.+)", 1, 0.90),
                (r"Owner:\s*(.+)", 1, 0.80),
                (r"Registered Owner:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "survey_number",
            [
                (r"Survey Number:\s*(.+)", 1, 0.95),
                (r"Survey No\.?\s*(.+)", 1, 0.90),
                (r"S\.?\s*No\.?\s*(.+)", 1, 0.75),
                (r"Khasra No\.?\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "area",
            [
                (r"Area:\s*([\d.]+)\s*hectares", 1, 0.95),
                (r"Area:\s*([\d.]+)\s*ha", 1, 0.92),
                (r"Area:\s*([\d.]+)\s*acre", 1, 0.90),
                (r"Extent:\s*([\d.]+)\s*hectares", 1, 0.85),
                (r"Area\s*=\s*([\d.]+)\s*hectares", 1, 0.80),
            ],
        ),
        (
            "registration_date",
            [
                (r"Date of Registration:\s*(.+)", 1, 0.95),
                (r"Registration Date:\s*(.+)", 1, 0.92),
                (r"Registered On:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "registration_number",
            [
                (r"Registration Number:\s*(.+)", 1, 0.95),
                (r"Reg\.?\s*No\.?\s*(.+)", 1, 0.85),
                (r"Doc\.?\s*No\.?\s*(.+)", 1, 0.75),
            ],
        ),
        (
            "government_id_present",
            [
                (r"Government ID:\s*(\w+)", 1, 0.95),
                (r"Aadhaar:\s*(\w+)", 1, 0.90),
                (r"PAN:\s*(\w+)", 1, 0.90),
                (r"Identity Proof:\s*(\w+)", 1, 0.80),
            ],
        ),
    ],
    "mutation_extract": [
        (
            "mutation_number",
            [
                (r"Mutation Number:\s*(.+)", 1, 0.95),
                (r"Mutation No\.?\s*(.+)", 1, 0.90),
                (r"Mutation Ref\.?\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "from_owner",
            [
                (r"From Owner:\s*(.+)", 1, 0.95),
                (r"Transferor:\s*(.+)", 1, 0.90),
                (r"From:\s*(.+)", 1, 0.70),
            ],
        ),
        (
            "to_owner",
            [
                (r"To Owner:\s*(.+)", 1, 0.95),
                (r"Transferee:\s*(.+)", 1, 0.90),
                (r"To:\s*(.+)", 1, 0.70),
            ],
        ),
        (
            "mutation_type",
            [
                (r"Mutation Type:\s*(\w+)", 1, 0.95),
                (r"Nature of Mutation:\s*(\w+)", 1, 0.90),
                (r"Type:\s*(\w+)", 1, 0.65),
            ],
        ),
        (
            "mutation_date",
            [
                (r"Mutation Date:\s*(.+)", 1, 0.95),
                (r"Date of Mutation:\s*(.+)", 1, 0.92),
                (r"Mutated On:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "document_reference",
            [
                (r"Document Reference:\s*(.+)", 1, 0.95),
                (r"Doc Ref\.?\s*(.+)", 1, 0.85),
                (r"Reference:\s*(.+)", 1, 0.65),
            ],
        ),
    ],
    "award_copy": [
        (
            "award_number",
            [
                (r"Award Number:\s*(.+)", 1, 0.95),
                (r"Award No\.?\s*(.+)", 1, 0.90),
                (r"Award Ref\.?\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "award_date",
            [
                (r"Award Date:\s*(.+)", 1, 0.95),
                (r"Date of Award:\s*(.+)", 1, 0.92),
                (r"Awarded On:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "award_amount",
            [
                (r"Award Amount:\s*Rs\.\s*([\d,.]+)", 1, 0.95),
                (r"Award Amount:\s*INR\s*([\d,.]+)", 1, 0.92),
                (r"Award Amount:\s*₹\s*([\d,.]+)", 1, 0.92),
                (r"Compensation:\s*Rs\.\s*([\d,.]+)", 1, 0.85),
                (r"Award Amount:\s*([\d,.]+)", 1, 0.75),
            ],
        ),
        (
            "authority",
            [
                (r"Authority:\s*(.+)", 1, 0.95),
                (r"Issued By:\s*(.+)", 1, 0.90),
                (r"Competent Authority:\s*(.+)", 1, 0.88),
            ],
        ),
        (
            "parcel",
            [
                (r"Parcel:\s*(.+)", 1, 0.95),
                (r"Parcel No\.?\s*(.+)", 1, 0.90),
                (r"Property:\s*(.+)", 1, 0.70),
            ],
        ),
        (
            "status",
            [
                (r"Status:\s*(\w+)", 1, 0.95),
                (r"State:\s*(\w+)", 1, 0.70),
            ],
        ),
    ],
    "court_order": [
        (
            "case_number",
            [
                (r"Case Number:\s*(.+)", 1, 0.95),
                (r"Case No\.?\s*(.+)", 1, 0.90),
                (r"Suit No\.?\s*(.+)", 1, 0.85),
                (r"Petition No\.?\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "court",
            [
                (r"Court:\s*(.+)", 1, 0.95),
                (r"Court Name:\s*(.+)", 1, 0.92),
                (r"Before:\s*(.+)", 1, 0.70),
            ],
        ),
        (
            "date",
            [
                (r"Date:\s*(.+)", 1, 0.90),
                (r"Order Date:\s*(.+)", 1, 0.92),
                (r"Order Passed On:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "status",
            [
                (r"Status:\s*(\w+)", 1, 0.95),
                (r"Case Status:\s*(\w+)", 1, 0.92),
                (r"Disposition:\s*(\w+)", 1, 0.80),
            ],
        ),
        (
            "summary",
            [
                (r"Summary:\s*(.+)", 1, 0.90),
                (r"Order:\s*(.+)", 1, 0.85),
                (r"Subject:\s*(.+)", 1, 0.80),
            ],
        ),
    ],
    "mortgage_deed": [
        (
            "mortgagor",
            [
                (r"Mortgagor:\s*(.+)", 1, 0.95),
                (r"Borrower:\s*(.+)", 1, 0.90),
                (r"Debtor:\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "mortgagee",
            [
                (r"Mortgagee:\s*(.+)", 1, 0.95),
                (r"Lender:\s*(.+)", 1, 0.90),
                (r"Bank:\s*(.+)", 1, 0.85),
                (r"Creditor:\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "mortgage_amount",
            [
                (r"Mortgage Amount:\s*Rs\.\s*([\d,.]+)", 1, 0.95),
                (r"Mortgage Amount:\s*INR\s*([\d,.]+)", 1, 0.92),
                (r"Mortgage Amount:\s*₹\s*([\d,.]+)", 1, 0.92),
                (r"Principal Amount:\s*Rs\.\s*([\d,.]+)", 1, 0.85),
                (r"Mortgage Amount:\s*([\d,.]+)", 1, 0.75),
            ],
        ),
        (
            "date",
            [
                (r"Date:\s*(.+)", 1, 0.90),
                (r"Mortgage Date:\s*(.+)", 1, 0.92),
                (r"Execution Date:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "property",
            [
                (r"Property:\s*Parcel\s*(.+)", 1, 0.95),
                (r"Property:\s*(.+)", 1, 0.80),
                (r"Parcel:\s*(.+)", 1, 0.75),
            ],
        ),
    ],
    "payment_receipt": [
        (
            "payment_reference",
            [
                (r"Payment Reference:\s*(.+)", 1, 0.95),
                (r"Payment Ref\.?\s*(.+)", 1, 0.90),
                (r"Receipt No\.?\s*(.+)", 1, 0.85),
                (r"Transaction Ref\.?\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "payment_date",
            [
                (r"Payment Date:\s*(.+)", 1, 0.95),
                (r"Date of Payment:\s*(.+)", 1, 0.92),
                (r"Paid On:\s*(.+)", 1, 0.85),
                (r"Date:\s*(.+)", 1, 0.70),
            ],
        ),
        (
            "amount",
            [
                (r"Amount:\s*Rs\.\s*([\d,.]+)", 1, 0.95),
                (r"Amount:\s*INR\s*([\d,.]+)", 1, 0.92),
                (r"Amount:\s*₹\s*([\d,.]+)", 1, 0.92),
                (r"Amount Paid:\s*Rs\.\s*([\d,.]+)", 1, 0.90),
                (r"Amount:\s*([\d,.]+)", 1, 0.75),
            ],
        ),
        (
            "mode",
            [
                (r"Mode:\s*(\w+)", 1, 0.90),
                (r"Payment Mode:\s*(\w+)", 1, 0.92),
                (r"Mode of Payment:\s*(\w+)", 1, 0.92),
            ],
        ),
        (
            "status",
            [
                (r"Status:\s*(\w+)", 1, 0.95),
                (r"Payment Status:\s*(\w+)", 1, 0.92),
            ],
        ),
    ],
    "notice": [
        (
            "notice_number",
            [
                (r"Notice Number:\s*(.+)", 1, 0.95),
                (r"Notice No\.?\s*(.+)", 1, 0.90),
                (r"Notice Ref\.?\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "date",
            [
                (r"Date:\s*(.+)", 1, 0.90),
                (r"Notice Date:\s*(.+)", 1, 0.92),
                (r"Issued On:\s*(.+)", 1, 0.85),
            ],
        ),
        (
            "subject",
            [
                (r"Subject:\s*(.+)", 1, 0.92),
                (r"Re:\s*(.+)", 1, 0.80),
            ],
        ),
        (
            "issued_by",
            [
                (r"Issued by:\s*(.+)", 1, 0.95),
                (r"Issuing Authority:\s*(.+)", 1, 0.92),
                (r"From:\s*(.+)", 1, 0.70),
            ],
        ),
    ],
}


def extract_fields(
    text: str,
    document_type: str,
) -> dict[str, ExtractedField]:
    """Extract structured fields from OCR text.

    Args:
        text: The full extracted text from OCR
        document_type: The document type (title_deed, court_order, etc.)

    Returns:
        Dict of field_name → ExtractedField. Fields not found have
        field_value=None, confidence=0.0, source_text=None, page=None.
    """
    fields: dict[str, ExtractedField] = {}
    field_defs = _FIELD_DEFINITIONS.get(document_type, [])

    for field_name, patterns in field_defs:
        matched = False
        for pattern, group_idx, confidence in patterns:
            match = re.search(pattern, text)
            if match:
                raw_value = match.group(group_idx).strip()
                value: str | float | bool | None = raw_value
                # Convert "Present" / "Absent" to boolean for the
                # government_id_present flag.
                if field_name == "government_id_present":
                    value = raw_value.lower() in (
                        "present",
                        "yes",
                        "true",
                        "attached",
                        "verified",
                    )
                else:
                    # Try float conversion for amounts / areas
                    try:
                        value = float(raw_value.replace(",", ""))
                    except (ValueError, TypeError):
                        pass

                source_text = match.group(0)
                # page is always None — see the module-level note above
                # about why we never fabricate page numbers.
                page = None

                fields[field_name] = ExtractedField(
                    field_name=field_name,
                    field_value=value,
                    confidence=confidence,
                    source_text=source_text,
                    page=page,
                )
                matched = True
                break

        if not matched:
            fields[field_name] = ExtractedField(
                field_name=field_name,
                field_value=None,
                confidence=0.0,
                source_text=None,
                page=None,
            )

    return fields


def get_expected_fields(document_type: str) -> list[str]:
    """Return the list of expected field names for a document type."""
    return [name for name, _ in _FIELD_DEFINITIONS.get(document_type, [])]
