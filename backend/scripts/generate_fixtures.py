"""Generate real text-native PDF + image fixtures for Layer 5 / Step 2.

Creates fixtures under ``backend/fixtures/documents/`` keyed to match
the seeded ``documents.file_ref`` values (``s3://eclipse-synthetic/<key>``).

Generated fixtures:
  - title_deed-PARC001.pdf        — text-native PDF (pdfplumber can extract)
  - mutation_extract-PARC002.pdf  — text-native PDF
  - award_copy-PARC004.pdf        — text-native PDF
  - notice-PARC018.pdf            — text-native PDF
  - court_order-PARC007.pdf       — text-native PDF
  - mortgage_deed-PARC010.pdf     — text-native PDF
  - payment_receipt-PARC005.pdf   — text-native PDF
  - title_deed-PARC001-image.png  — image of a title-deed paragraph (for OCR)
  - corrupt.pdf                   — empty/invalid PDF (negative test)
  - unsupported.docx              — unsupported format (negative test)

All fixture contents are SYNTHETIC. No real names, Aadhaar, or PAN.
Government IDs are represented only as the word "Present" — never
as a number.
"""

from __future__ import annotations

import sys
from pathlib import Path

FIXTURES_DIR = Path("/home/z/my-project/eclipse_nexus/backend/fixtures/documents")


CONTENT_TITLE_DEED = """TITLE DEED

This document certifies the ownership of the parcel described herein.

Owner Name: Aarav Sharma
Survey Number: SUR/2024/001
Area: 2.50 hectares
Date of Registration: 2024-01-15
Registration Number: REG-PARC001-001
Government ID: Present
"""

CONTENT_MUTATION = """MUTATION EXTRACT

Mutation Number: MUT-PARC002-001
From Owner: Previous Owner One
To Owner: Diya Verma
Mutation Type: Sale
Mutation Date: 2024-02-10
Document Reference: s3://eclipse-synthetic/mutation_extract-PARC002.pdf
"""

CONTENT_AWARD = """LAND ACQUISITION AWARD

Award Number: AWD-PARC004-001
Award Date: 2024-03-05
Award Amount: Rs. 750000.00
Authority: Synthetic Land Acquisition Authority
Parcel: PARC004
Status: Issued
"""

CONTENT_NOTICE = """OFFICIAL NOTICE

Notice Number: NOT-PARC018-001
Date: 2024-04-12
Subject: Land acquisition notice for parcel PARC018
Issued by: Synthetic Revenue Authority
"""

CONTENT_COURT_ORDER = """COURT ORDER

Case Number: CIV-PARC007-001
Court: Synthetic District Court
Date: 2024-05-20
Status: Pending
Summary: Boundary dispute involving parcel PARC007.
"""

CONTENT_MORTGAGE = """MORTGAGE DEED

Mortgagor: Ishaan Gupta
Mortgagee: Synthetic Bank Alpha
Mortgage Amount: Rs. 1500000.00
Date: 2024-06-15
Property: Parcel PARC010
"""

CONTENT_PAYMENT = """PAYMENT RECEIPT

Payment Reference: PMT-PARC005-001
Payment Date: 2024-07-01
Amount: Rs. 675000.00
Mode: RTGS
Status: Completed
Parcel: PARC005
"""

CONTENT_IMAGE_TITLE_DEED = (
    "TITLE DEED\n\n"
    "Owner Name: Kiara Mehta\n"
    "Survey Number: SUR/2024/002\n"
    "Area: 3.25 hectares\n"
    "Date of Registration: 2024-08-15\n"
    "Registration Number: REG-PARC001-IMG-001\n"
    "Government ID: Present\n"
)


def make_text_pdf(path: Path, text: str) -> None:
    """Create a text-native PDF via PyMuPDF (fitz)."""
    import fitz  # type: ignore[import-not-found]

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    lines = text.strip("\n").split("\n")
    y = 72
    for line in lines:
        if line.strip():
            page.insert_text(
                (72, y),
                line,
                fontsize=11,
                fontname="helv",
            )
        y += 16
    doc.save(str(path))
    doc.close()


def make_image_png(path: Path, text: str) -> None:
    """Create a PNG image of the text via PIL — used for OCR testing."""
    from PIL import Image, ImageDraw, ImageFont

    width, height = 800, 600
    img = Image.new("RGB", (width, height), color="white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()

    y = 30
    for line in text.strip("\n").split("\n"):
        draw.text((30, y), line, fill="black", font=font)
        y += 28
    img.save(str(path), "PNG")


def make_corrupt_pdf(path: Path) -> None:
    """Write a file with a .pdf extension that is NOT a valid PDF."""
    path.write_bytes(b"NOT A REAL PDF CONTENT - corrupt fixture for negative tests")


def make_unsupported_file(path: Path) -> None:
    """Write a .docx file with arbitrary bytes (unsupported format)."""
    path.write_bytes(b"PK\x03\x04corrupt docx fixture for unsupported-format tests")


def main() -> int:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    pdfs = [
        ("title_deed-PARC001.pdf", CONTENT_TITLE_DEED),
        ("mutation_extract-PARC002.pdf", CONTENT_MUTATION),
        ("award_copy-PARC004.pdf", CONTENT_AWARD),
        ("notice-PARC018.pdf", CONTENT_NOTICE),
        ("court_order-PARC007.pdf", CONTENT_COURT_ORDER),
        ("mortgage_deed-PARC010.pdf", CONTENT_MORTGAGE),
        ("payment_receipt-PARC005.pdf", CONTENT_PAYMENT),
    ]
    for name, content in pdfs:
        out = FIXTURES_DIR / name
        make_text_pdf(out, content)
        print(f"  created PDF: {out.name} ({out.stat().st_size} bytes)")

    png = FIXTURES_DIR / "title_deed-PARC001-image.png"
    make_image_png(png, CONTENT_IMAGE_TITLE_DEED)
    print(f"  created PNG: {png.name} ({png.stat().st_size} bytes)")

    corrupt = FIXTURES_DIR / "corrupt.pdf"
    make_corrupt_pdf(corrupt)
    print(f"  created corrupt PDF: {corrupt.name} ({corrupt.stat().st_size} bytes)")

    unsupported = FIXTURES_DIR / "unsupported.docx"
    make_unsupported_file(unsupported)
    print(
        f"  created unsupported docx: {unsupported.name} "
        f"({unsupported.stat().st_size} bytes)"
    )

    readme = FIXTURES_DIR / "README.md"
    readme.write_text(
        "# Document fixtures (Layer 5 / Step 2)\n\n"
        "All fixture contents are SYNTHETIC. No real names, Aadhaar, PAN,\n"
        "or any real government identifiers. Government IDs are\n"
        'represented only as the literal word "Present" — never as a\n'
        "number.\n\n"
        "Used by:\n"
        "  - backend/tests/test_layer5_step2_real_ocr.py\n"
        "  - backend/app/intelligence/file_resolver.py\n\n"
        "Mapping:\n"
        "  s3://eclipse-synthetic/<key>  ->  ./<key>\n"
    )
    print(f"  created README: {readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
