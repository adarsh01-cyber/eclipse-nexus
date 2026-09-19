# ECLIPSE NEXUS — LAYER 5 / STEP 1
## DOCUMENT INTELLIGENCE ARCHITECTURE & IMPLEMENTATION

---

## 1. Objective

Transform existing parcel documents into structured, traceable evidence
via OCR, field extraction, validation, and provenance tracking — without
modifying the Layer 4 RiskEngine.

---

## 2. Existing Document Architecture

| Component | Status |
|---|---|
| `documents` table | ✅ EXISTS (Layer 1) — id, parcel_id, document_type, file_ref, file_size, mime_type, uploaded_at |
| `GET /api/v1/parcels/{id}/documents` | ✅ EXISTS (Layer 1) — lists documents |
| MinIO (docker-compose.yml) | ✅ CONFIGURED — no client code implemented |
| OCR | ❌ NOT EXISTING |
| Field extraction | ❌ NOT EXISTING |
| Document validation | ❌ NOT EXISTING |

Seeded document types: `title_deed`, `mutation_extract`, `award_copy`,
`notice`, `court_order`, `mortgage_deed`, `payment_receipt`.

---

## 3. Layer 5 Boundary

**Does:** OCR, field extraction, validation, provenance, confidence reporting
**Does NOT:** Risk scoring, legal conclusions, predictive decisions, AI/RAG

---

## 4-8. OCR, Extraction, Validation, Provenance, Privacy

### OCR Architecture
- `OCRProvider` protocol (interface)
- `MockOCRProvider` (deterministic, no external API)
- Future: `TesseractOCRProvider` or cloud provider — pluggable

### Extraction Model
```python
ExtractionResult:
  document_id, document_type, parcel_id
  extracted_text, fields (dict[str, ExtractedField])
  confidence, validation_status, validation_errors
  provider, extracted_at

ExtractedField:
  field_name, field_value, confidence
  source_text, page  ← provenance
```

### Validation
- `valid` / `invalid` / `incomplete` / `uncertain`
- Checks: required fields, date format, numeric format, status values
- No legal conclusions

### Privacy
- Mock OCR text uses "Government ID: Present" — never raw Aadhaar/PAN
- Boolean flags: `government_id_present=True`
- Verified: no `0000-1111-2222` or `AAAA0000A` in any extraction output

---

## 9. RiskEngine Boundary

Layer 4 RiskEngine is **unchanged**. Tests verify:
- 9 dimensions still exist
- ALERT_THRESHOLD still 60
- No new risk rules added
- No risk score modifications

---

## 10. API

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/documents/{document_id}/extract` | POST | Extract structured data from a document |
| `/api/v1/parcels/{parcel_id}/documents/extract` | POST | Extract all documents for a parcel |

Backward compatible — existing `GET /parcels/{id}/documents` unchanged.

---

## 11. Database Impact

**0 migrations. 0 new tables. 0 new columns.**

Uses the existing `documents` table. Extraction results are computed
in-memory and returned to the caller — NOT persisted.

---

## 12. Tests

21 tests covering: OCR, field extraction, validation, service, API,
privacy, RiskEngine boundary.

---

## 13. Real PostgreSQL Verification

| Check | Result |
|---|---|
| Document 1 extract returns valid result | ✅ (title_deed, confidence=0.9, valid) |
| 6 fields extracted | ✅ (owner_name, survey_number, area, etc.) |
| No Aadhaar/PAN in extraction | ✅ |
| Layer 4 risk data unchanged | ✅ (55 RAs, 10 alerts, risk_score=15 for PARC001) |

---

## 14. Full Regression

```
Backend:  346 passed (325 Layer 0-4 + 21 Layer 5)
Frontend: 25 passed
mypy:     no issues in 63 files
black:    84 files unchanged
tsc:      No errors
lint:     No warnings
build:    All 4 routes compile
```

---

## 15. Known Limitations

1. Mock OCR (not real OCR — generates synthetic text based on document type)
2. Not persisted (extraction results are computed on-demand)
3. Browser verification BLOCKED
4. No RAG / AI copilot / satellite / blockchain

---

## 16. Future Integration Points

- RiskEngine DOC-001/002/003 rules can consume `validation_status` to
  improve document risk scoring (future step, no changes needed here)
- Alert generation could trigger on `validation_status == "invalid"`
- Extraction results could be persisted in a future `document_extractions`
  table (requires migration — not in this step)

---

## Files Created (9)
- `backend/app/intelligence/__init__.py`
- `backend/app/intelligence/config.py`
- `backend/app/intelligence/models.py`
- `backend/app/intelligence/ocr.py`
- `backend/app/intelligence/extractor.py`
- `backend/app/intelligence/validator.py`
- `backend/app/intelligence/service.py`
- `backend/app/api/v1/endpoints/intelligence.py`
- `backend/tests/test_layer5_intelligence.py` (21 tests)

## Files Modified (1)
- `backend/app/api/v1/api.py` — registered intelligence router

---

**STATUS: ✅ PASS**

**STOPPING HERE. DO NOT START LAYER 5 STEP 2.**
