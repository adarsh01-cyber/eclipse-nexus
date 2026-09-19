"""Smoke test: verify LocalOCRProvider can read the generated fixtures."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.intelligence.ocr import LocalOCRProvider, MockOCRProvider

REFS = [
    ("s3://eclipse-synthetic/title_deed-PARC001.pdf", "application/pdf", "title_deed"),
    ("s3://eclipse-synthetic/mutation_extract-PARC002.pdf", "application/pdf", "mutation_extract"),
    ("s3://eclipse-synthetic/award_copy-PARC004.pdf", "application/pdf", "award_copy"),
    ("s3://eclipse-synthetic/notice-PARC018.pdf", "application/pdf", "notice"),
    ("s3://eclipse-synthetic/court_order-PARC007.pdf", "application/pdf", "court_order"),
    ("s3://eclipse-synthetic/mortgage_deed-PARC010.pdf", "application/pdf", "mortgage_deed"),
    ("s3://eclipse-synthetic/payment_receipt-PARC005.pdf", "application/pdf", "payment_receipt"),
    ("s3://eclipse-synthetic/title_deed-PARC001-image.png", "image/png", "title_deed"),
    ("s3://eclipse-synthetic/missing-file-PARC999.pdf", "application/pdf", "title_deed"),
    ("s3://eclipse-synthetic/corrupt.pdf", "application/pdf", "title_deed"),
    ("s3://eclipse-synthetic/unsupported.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "title_deed"),
]

p = LocalOCRProvider()
for ref, mime, dt in REFS:
    text, conf, name = p.extract_text(ref, mime, dt)
    snippet = text.replace("\n", " | ")[:80]
    print(f"  [{name:18s}] conf={conf:.2f}  ref={ref}")
    print(f"    text: {snippet!r}")

print("\n--- MockOCRProvider (backwards-compat sanity check) ---")
m = MockOCRProvider()
text, conf, name = m.extract_text("s3://eclipse-synthetic/title_deed-PARC001.pdf", "application/pdf", "title_deed")
print(f"  [{name}] conf={conf:.2f}")
print(f"  first 100 chars: {text[:100]!r}")
