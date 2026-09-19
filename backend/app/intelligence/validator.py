"""Document validation — deterministic checks on extraction results.

Validation produces one of: ``valid``, ``invalid``, ``incomplete``,
``uncertain``. Validation NEVER makes legal conclusions — it only
checks data integrity.

Layer 5 / Step 2 enhancements:
- Multiple date formats accepted (``YYYY-MM-DD``, ``DD/MM/YYYY``,
  ``DD-MM-YYYY``, ``DD.MM.YYYY``).
- Survey-number format validation (must be non-empty alphanumeric
  with at least one digit; reasonable length).
- Numeric amount must be non-negative.
- Empty/whitespace string values flagged as missing.
- File-unavailable extractions are reported as ``uncertain`` (not
  ``invalid``) because we cannot validate fields that were never
  extracted.
"""

from __future__ import annotations

import re

from app.intelligence.models import ExtractedField

# ---------------------------------------------------------------------------
# Accepted date formats (Layer 5 / Step 2 — multiple real-world formats)
# ---------------------------------------------------------------------------

_DATE_PATTERNS = (
    re.compile(r"\d{4}-\d{2}-\d{2}"),  # 2024-01-15
    re.compile(r"\d{1,2}/\d{1,2}/\d{4}"),  # 15/01/2024
    re.compile(r"\d{1,2}-\d{1,2}-\d{4}"),  # 15-01-2024
    re.compile(r"\d{1,2}\.\d{1,2}\.\d{4}"),  # 15.01.2024
    re.compile(r"\d{1,2}\s+\w+\s+\d{4}"),  # 15 January 2024
)

# Survey number must be 2-30 chars, alphanumeric with separators.
_SURVEY_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-/_\.]{0,29}$")


def _is_valid_date(value: str) -> bool:
    """Return True if value matches any accepted date format."""
    return any(p.search(value) for p in _DATE_PATTERNS)


def _is_valid_survey(value: str) -> bool:
    """Return True if value looks like a survey number."""
    if not (2 <= len(value) <= 30):
        return False
    if not _SURVEY_PATTERN.match(value):
        return False
    # Must contain at least one digit (otherwise "Title Deed" would match).
    return any(c.isdigit() for c in value)


def validate_extraction(
    document_type: str,
    fields: dict[str, ExtractedField],
) -> tuple[str, list[str]]:
    """Validate an extraction result.

    Returns:
        Tuple of (validation_status, validation_errors)
    """
    errors: list[str] = []

    # Special case: file unavailable — every field is None.
    # Report as "uncertain" rather than "invalid" because we have
    # no extracted data to validate.
    if fields and all(f.field_value is None for f in fields.values()):
        return "uncertain", ["file_unavailable_or_unreadable_no_fields_extracted"]

    # Check required fields per document type
    required_fields = _REQUIRED_FIELDS.get(document_type, [])
    for field_name in required_fields:
        field = fields.get(field_name)
        if field is None or field.field_value is None:
            errors.append(f"Required field '{field_name}' is missing or null")

    # Validate field formats
    for field_name, field in fields.items():
        if field.field_value is None:
            continue
        value = field.field_value

        # Treat empty/whitespace strings as missing
        if isinstance(value, str) and not value.strip():
            errors.append(f"Field '{field_name}' is empty or whitespace")
            continue

        # Date format validation — accept multiple formats
        if (
            "date" in field_name
            and isinstance(value, str)
            and not _is_valid_date(value)
        ):
            errors.append(f"Field '{field_name}' has invalid date format: {value}")

        # Numeric validation — amount must be a non-negative number
        if "amount" in field_name and not isinstance(value, (int, float)):
            errors.append(f"Field '{field_name}' should be numeric but got: {value!r}")
        elif "amount" in field_name and isinstance(value, (int, float)) and value < 0:
            errors.append(f"Field '{field_name}' has negative amount: {value}")

        # Area must be positive
        if field_name == "area" and isinstance(value, (int, float)) and value <= 0:
            errors.append(f"Field 'area' must be positive, got: {value}")

        # Survey number format validation
        if (
            field_name in ("survey_number", "parcel")
            and isinstance(value, str)
            and not _is_valid_survey(value)
        ):
            errors.append(f"Field '{field_name}' has unexpected survey format: {value}")

        # Status validation (should be a known word)
        if (
            field_name == "status"
            and isinstance(value, str)
            and value.lower() not in _VALID_STATUSES
        ):
            errors.append(f"Field '{field_name}' has unexpected status: {value}")

    # Determine overall validation status
    if not errors:
        # No errors AND all required fields present → valid.
        required_ok = all(
            f.field_value is not None
            for name, f in fields.items()
            if name in required_fields
        )
        if required_ok or not required_fields:
            return "valid", []
        return "incomplete", errors
    if any("missing" in e or "null" in e or "empty" in e for e in errors):
        return "incomplete", errors
    return "invalid", errors


# Required fields per document type
_REQUIRED_FIELDS: dict[str, list[str]] = {
    "title_deed": ["owner_name", "survey_number", "area"],
    "mutation_extract": ["mutation_number", "from_owner", "to_owner"],
    "award_copy": ["award_number", "award_date", "award_amount"],
    "court_order": ["case_number", "court", "status"],
    "mortgage_deed": ["mortgagor", "mortgagee", "mortgage_amount"],
    "payment_receipt": ["payment_reference", "amount", "status"],
    "notice": ["notice_number", "date"],
}

_VALID_STATUSES = frozenset(
    {
        "pending",
        "disposed",
        "withdrawn",
        "dismissed",
        "issued",
        "contested",
        "completed",
        "active",
        "released",
        "present",
        "absent",
        "cancelled",
        "rejected",
        "approved",
        "paid",
        "unpaid",
        "partial",
    }
)
