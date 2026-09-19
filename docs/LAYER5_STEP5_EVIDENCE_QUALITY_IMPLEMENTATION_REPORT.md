# ECLIPSE NEXUS — LAYER 5 / STEP 5
## EVIDENCE QUALITY & RISK-INPUT READINESS
## IMPLEMENTATION REPORT

---

## 1. Objective

Prepare persisted `DocumentEvidence` to become a reliable,
deterministic evidence source for a FUTURE RiskEngine integration.

```
DOCUMENT
   ↓
OCR
   ↓
EXTRACTION
   ↓
VALIDATION
   ↓
PERSISTED EVIDENCE
   ↓
EVIDENCE QUALITY / NORMALIZATION     ← Step 5 (NEW)
   ↓
SAFE STRUCTURED EVIDENCE CONTRACT    ← Step 5 (NEW)
   ↓
[FUTURE RISK INTEGRATION — NOT IMPLEMENTED]
```

This step produces a SAFE, DETERMINISTIC, STRUCTURED EVIDENCE
CONTRACT that a future step can consume. It does NOT connect
document evidence to the RiskEngine. The RiskEngine remains
completely authoritative and untouched.

### Design principle (per spec)

| Question | Answered by |
|---|---|
| "WHAT did the document extraction system find?" | Document Evidence |
| "HOW complete and traceable is that extracted evidence?" | **Evidence Quality (Step 5)** |
| "WHAT risk score does the authoritative risk model calculate?" | RiskEngine (Layer 4) |

These three responsibilities are NOT mixed.

---

## 2. Existing Architecture Inspected

| Component | Status (before Step 5) |
|---|---|
| `DocumentEvidence` model | ✅ EXISTS (Step 3) — 15 columns, JSONB `fields` + `validation_errors` |
| `EvidencePersistenceService` | ✅ EXISTS (Step 3) — `get_latest_evidence`, `get_evidence_history`, `get_parcel_evidence` |
| `DocumentIntelligenceService` | ✅ EXISTS (Step 2) — provider chain, extraction, validation |
| `extractor.get_expected_fields(doctype)` | ✅ EXISTS (Step 2) — returns the expected field set per document type |
| `ExtractedField` Pydantic model | ✅ EXISTS (Step 1) — `field_name`, `field_value`, `confidence`, `source_text`, `page` |
| `HIGH_CONFIDENCE_THRESHOLD = 0.85` | ✅ EXISTS (Step 2 config) — reused for quality thresholds |
| Layer 4 RiskEngine | ✅ EXISTS (Layer 4) — must NOT be modified |
| Evidence Quality model | ❌ NOT EXISTING — added in Step 5 |
| Quality service / endpoints | ❌ NOT EXISTING — added in Step 5 |

### Threshold conventions inspected

Layer 4 uses 4-tier scoring (`low`/`medium`/`high`/`critical`) with
thresholds at 29/59/84. Layer 5 Step 2 defines
`HIGH_CONFIDENCE_THRESHOLD = 0.85`. Step 5 reuses these conventions
rather than inventing new ones (per the spec's "STOP and document"
rule for thresholds).

---

## 3. Evidence Quality Model

### Quality dimensions (all derived from persisted evidence metadata)

| Dimension | Source | Range |
|---|---|---|
| `confidence` | `DocumentEvidence.confidence` | 0.0 – 1.0 |
| `validation` | `DocumentEvidence.validation_status` | `valid` / `invalid` / `incomplete` / `uncertain` |
| `field_completeness` | ratio of non-null extracted fields to expected fields for the document type | 0.0 – 1.0 |
| `provenance_completeness` | ratio of fields with `source_text` to total extracted fields | 0.0 – 1.0 |
| `provider` | `DocumentEvidence.provider` (informational) | string |
| `extraction_version` | `DocumentEvidence.extraction_version` (informational) | string |
| `assessed_at` | calculation timestamp (UTC, on-demand) | datetime |

### What this is NOT

- **NOT a probabilistic AI score** — pure deterministic functions.
- **NOT a legal validity score** — validation here means the
  deterministic validator passed, not legal validity.
- **NOT a risk score** — the 4 quality tiers use distinct names
  (`high`/`medium`/`low`/`insufficient`) to avoid confusion with
  Layer 4 risk levels (`low`/`medium`/`high`/`critical`).

---

## 4. Deterministic Calculation

**File:** `backend/app/intelligence/evidence_quality.py`

Pure functions, no DB writes, no network, no AI, no LLM.

### Thresholds (DOCUMENTED — not invented)

| Constant | Value | Source / Rationale |
|---|---|---|
| `CONFIDENCE_HIGH` | `0.85` | Reused from `app/intelligence/config.py` (Step 2's `HIGH_CONFIDENCE_THRESHOLD`). Marks the boundary above which the OCR provider considers an extraction "high confidence". |
| `CONFIDENCE_MEDIUM` | `0.60` | New in Step 5. Mirrors Layer 4's `ALERT_THRESHOLD / 100` ratio (60%). Below high but above low. |
| `CONFIDENCE_LOW` | `0.30` | New in Step 5. Below 30% means the OCR found almost nothing usable. |

### Quality status derivation (deterministic)

| Status | Condition |
|---|---|
| `high` | confidence ≥ 0.85 AND validation == `valid` AND field_completeness == 1.0 |
| `medium` | confidence ≥ 0.60 AND validation in {`valid`, `incomplete`} |
| `low` | confidence ≥ 0.30 OR validation == `invalid` |
| `insufficient` | everything else (incl. validation == `uncertain` OR provider == `real-unavailable`) |

The `insufficient` tier intentionally captures both "no data"
(`uncertain`) and "OCR couldn't read the file" (`real-unavailable`).

### Why these names?

The 4 quality tiers (`high`/`medium`/`low`/`insufficient`) intentionally
differ from Layer 4's risk levels (`low`/`medium`/`high`/`critical`).
Specifically, Layer 4 has `critical` (the worst tier) while Step 5 has
`insufficient` (the worst tier) — they cannot be confused.

---

## 5. Field Completeness

`calculate_field_completeness(fields, document_type)`:

1. Calls `extractor.get_expected_fields(document_type)` to get the
   expected field set for that document type.
2. Counts how many expected fields have a non-null `field_value` in
   the persisted evidence.
3. Returns `found / len(expected)` (or 0.0 if no expected fields).

### What this is NOT

- Does NOT assume every document contains every possible field.
- Does NOT infer missing values.
- Does NOT generate values.
- For unknown document types (no expected fields defined) → returns
  `0.0` (completeness is undefined).

### Example

```
Expected for title_deed: [owner_name, survey_number, area,
  registration_date, registration_number, government_id_present]
  → 6 fields

Extracted:
  owner_name = "Aarav Sharma"          (non-null)
  survey_number = "SUR/2024/001"      (non-null)
  area = 2.5                           (non-null)
  registration_date = "2024-01-15"     (non-null)
  registration_number = "REG-001"     (non-null)
  government_id_present = True         (non-null)

→ 6/6 = 1.0 (full completeness)
```

If `area` were null: `5/6 = 0.8333`.

---

## 6. Provenance Completeness

`calculate_provenance_completeness(fields)`:

1. Filters to fields that were actually extracted (`field_value` is
   not None). Missing fields have nothing to prove.
2. Counts how many of those have `source_text` (not None).
3. Returns `with_source / len(extracted)` (or 0.0 if no extracted
   fields).

### Null page handling

**Critical:** `page = None` is legitimate per the Step 2 contract
("Do not fabricate page numbers or coordinates"). The OCR provider
protocol returns plain text without reliable page boundaries, so
`page` is always `None` in the current implementation.

A null `page` does NOT lower provenance completeness. Only
`source_text` is required for provenance.

### What this is NOT

- Never fabricates page numbers.
- Never fabricates source text.
- Never lowers completeness because `page` is null.

---

## 7. Validation Handling

The quality layer does NOT reinterpret validation semantics. It
passes through the validation status verbatim from
`DocumentEvidence.validation_status`:

- `valid` → quality considers this a positive signal (eligible for
  `high` tier).
- `invalid` → quality forces `low` tier at best.
- `incomplete` → quality considers this a medium signal (eligible
  for `medium` tier if confidence ≥ 0.60).
- `uncertain` → quality forces `insufficient` tier.

### What this is NOT

- Does NOT write legal conclusions. "valid" here means the
  deterministic validator passed, NOT legal validity.
- Does NOT modify the validation status.
- Does NOT re-run validation.
- Does NOT modify `DocumentEvidence` rows.

The `validation_errors` list is preserved verbatim in the quality
snapshot (informational only) — it is not reinterpreted, scored, or
filtered.

---

## 8. Safe Evidence Contract

**Schema:** `EvidenceQualitySnapshot`

```python
class EvidenceQualitySnapshot(BaseModel):
    evidence_id: int
    document_id: int
    parcel_id: int
    version: int
    document_type: str
    provider: str
    extraction_version: str
    quality: EvidenceQualityDimensions  # confidence, validation,
                                         # field_completeness,
                                         # provenance_completeness
    quality_status: str  # high / medium / low / insufficient
    assessed_at: datetime
    validation_errors: list[str]  # informational, from the evidence row
```

### Explicitly EXCLUDED fields

The contract contains NONE of:

- `risk_score`
- `risk_level`
- `risk_assessment_id`
- `statutory_recommendation`
- `alert_type` / `severity` / `acknowledged`
- `extracted_text` (may contain PII)
- `fields` (the raw field values — may contain PII)
- `field_values`
- `source_text` (may contain PII)

The contract is **EVIDENCE-ONLY**. It contains only safe metadata
sufficient for a future RiskEngine consumer to decide whether to
trust the evidence.

### Parcel-level contract

```python
class ParcelEvidenceQualitySummary(BaseModel):
    parcel_id: int
    total_documents: int
    documents_with_evidence: int
    documents_valid: int
    documents_incomplete: int
    documents_uncertain: int
    documents_invalid: int
    average_confidence: float
    quality_status_counts: dict[str, int]  # {high, medium, low, insufficient}
    documents: list[EvidenceQualitySnapshot]
```

This is NOT a "parcel risk score". It is a document evidence quality
aggregate. The RiskEngine is NOT consulted.

---

## 9. API Changes

### New endpoints (Layer 5 / Step 5)

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/v1/documents/{document_id}/evidence/latest/quality` | GET | Quality snapshot for the latest evidence of a document |
| `/api/v1/documents/{document_id}/evidence/{evidence_id}/quality` | GET | Quality snapshot for a specific historical evidence row |
| `/api/v1/parcels/{parcel_id}/evidence/quality` | GET | Parcel-level quality aggregate |

All three are **read-only**. None of them write to the database.

### Backward compatibility

All existing Step 1-4 endpoints remain unchanged:

- `GET /api/v1/parcels/{parcel_id}/documents` ✅
- `POST /api/v1/documents/{document_id}/extract` ✅
- `POST /api/v1/parcels/{parcel_id}/documents/extract` ✅
- `POST /api/v1/documents/{document_id}/evidence` ✅
- `GET /api/v1/documents/{document_id}/evidence` ✅
- `GET /api/v1/documents/{document_id}/evidence/latest` ✅
- `GET /api/v1/parcels/{parcel_id}/evidence` ✅

No existing endpoint was modified. The frontend (Layer 5 / Step 4) is
unaffected — it does not yet call the quality endpoints (that would
be a future step).

---

## 10. Parcel Aggregation

`GET /api/v1/parcels/{parcel_id}/evidence/quality` returns a
`ParcelEvidenceQualitySummary`:

- One `EvidenceQualitySnapshot` per document that has evidence (only
  the latest version per document).
- Documents without evidence are counted in `total_documents` but do
  not produce a snapshot.
- Aggregates: `documents_valid`, `documents_incomplete`,
  `documents_uncertain`, `documents_invalid`,
  `average_confidence`, `quality_status_counts`.

### Query performance

The parcel quality endpoint reuses the Step 3
`EvidencePersistenceService.get_parcel_evidence` method, which uses
**2 queries** for any number of documents (no N+1):

1. `SELECT documents WHERE parcel_id = ?`
2. `SELECT document_evidence WHERE document_id IN (?, ?, ...)`

The quality calculation is done in-memory (pure functions) — no
additional DB queries.

### What this is NOT

- NOT a parcel risk score.
- NOT an acquisition risk.
- NOT connected to the RiskEngine.

---

## 11. Versioning

### Quality references a specific evidence ID/version

`EvidenceQualitySnapshot` carries `evidence_id` and `version`. The
caller can fetch quality for any historical version via
`GET /documents/{id}/evidence/{evidence_id}/quality`.

### Immutability preserved

Quality is **computed on-demand** from the persisted evidence row.
The evidence row is NEVER mutated. Historical evidence remains
independently assessable — calling `get_quality_by_evidence_id`
twice for the same row returns identical quality dimensions (only
`assessed_at` differs).

### No new persistence

The quality result is NOT persisted. There is no
`document_evidence_quality` table, no quality cache column, no
migration. Every request recomputes from the existing evidence.

---

## 12. Privacy Audit

### Source-level scan

Grepped `evidence_quality.py`, `evidence_quality_service.py`, and
`evidence_quality.py` endpoint for:
- `aadhaar`, `pan_number`
- `\d{4}-\d{4}-\d{4}` (Aadhaar format)
- `\b[A-Z]{5}\d{4}[A-Z]\b` (PAN format)

Result: **PASS**
- `evidence_quality.py` — zero matches.
- `evidence_quality_service.py` — zero matches.
- `evidence_quality.py` endpoint — only one match, in the module
  docstring explaining the privacy rule ("no Aadhaar/PAN"). No code
  path renders or persists a raw identifier.

### Snapshot content scan

The `EvidenceQualitySnapshot` deliberately EXCLUDES:
- `extracted_text` — may contain PII
- `fields` (raw field values) — may contain PII
- `source_text` snippets — may contain PII
- `field_values`

The snapshot contains only safe metadata: IDs, version, provider,
quality dimensions, quality_status, validation_errors (which are
generic strings like "Required field 'survey_number' is missing").

### `government_id_present` handling

Per the Step 2 contract, the extractor converts any "Government ID:"
label to a boolean `government_id_present` field. The raw Aadhaar/PAN
string is NEVER stored in `field_value`. The quality layer does not
even expose field values — only counts them via
`field_completeness`. The raw identifier cannot leak.

### Live verification

`scripts/verify_layer5_step5_postgres.py` step 8 scans the full
quality snapshot JSON + parcel summary JSON for the 4 sensitive
patterns after a real extraction. **PASS** — no sensitive patterns
in any response.

---

## 13. Database Impact

**ZERO schema changes. ZERO migrations. ZERO new tables. ZERO new
columns. ZERO new rows written.**

The quality layer is computed entirely from existing
`DocumentEvidence` rows. No new persistence is introduced.

Verified by the PostgreSQL verification script — every table count
is identical between `after_persist` and `after_quality` (quality
retrieval causes zero mutations):

```
✓ parcels              quality_delta=+0
✓ risk_assessments     quality_delta=+0
✓ alerts               quality_delta=+0
✓ audit_logs           quality_delta=+0
✓ document_evidence    quality_delta=+0
```

---

## 14. RiskEngine Isolation

### Source-level isolation

- `evidence_quality.py` does NOT import `app.risk.*`.
- `evidence_quality_service.py` does NOT import `app.risk.*`.
- `evidence_quality.py` endpoint does NOT import `app.risk.*`.
- The string `"RiskEngine"` appears only in docstring comments
  explaining the architectural rule (verified by tests that strip
  comments before asserting).

### Behavioral isolation

The `EvidenceQualityService` performs only:
- `SELECT` on `document_evidence` (via `EvidencePersistenceService`)
- `SELECT` on `documents` (via `EvidencePersistenceService`)

It does NOT touch `parcels`, `risk_assessments`, `alerts`, or
`audit_logs`. Verified by source inspection + by the PostgreSQL
verification script.

### Contract-level isolation

The `EvidenceQualitySnapshot` and `ParcelEvidenceQualitySummary`
Pydantic models explicitly forbid (via `extra="forbid"`):
- `risk_score`, `risk_level`, `risk_assessment_id`
- `statutory_recommendation`
- `alert_type`, `severity`, `acknowledged`
- `extracted_text`, `fields`, `field_values`, `source_text`

### Layer 4 unchanged

- `app/risk/config.py` — `RISK_DIMENSIONS` still has 9 dimensions,
  weights still sum to 1.0, `ALERT_THRESHOLD` still 60.
- `app/risk/engine.py`, `app/risk/rules.py`, `app/risk/alerts.py`,
  `app/risk/models.py` — byte-for-byte unchanged.

### Live PostgreSQL verification

`verify_layer5_step5_postgres.py` confirms:
- `risk_assessments` count: 55 → 55 (after persist + quality retrieval)
- `alerts` count: 25 → 25
- `parcels.risk_score` (PARC001): 15 → 15
- `parcels.statutory_recommendation` (PARC001): unchanged (hash matches)

---

## 15. Tests

**File:** `backend/tests/test_layer5_step5_evidence_quality.py` — **81 tests** covering all 27 required test groups:

| # | Test group | # tests | Status |
|---|---|---|---|
| 1 | valid evidence quality | 2 | ✅ |
| 2 | invalid evidence | 2 | ✅ |
| 3 | incomplete evidence | 1 | ✅ |
| 4 | uncertain evidence | 2 | ✅ |
| 5 | high confidence | 3 | ✅ |
| 6 | lower confidence | 4 | ✅ |
| 7 | field completeness | 4 | ✅ |
| 8 | missing fields | 3 | ✅ |
| 9 | provenance completeness | 4 | ✅ |
| 10 | null page handling | 2 | ✅ |
| 11 | null source handling | 2 | ✅ |
| 12 | provider handling | 4 | ✅ |
| 13 | version handling | 2 | ✅ |
| 14 | deterministic repeated calculation | 3 | ✅ |
| 15 | empty evidence | 2 | ✅ |
| 16 | missing evidence | 2 | ✅ |
| 17 | unknown document type | 3 | ✅ |
| 18 | malformed evidence | 4 | ✅ |
| 19 | privacy protection | 3 | ✅ |
| 20 | sensitive identifier protection | 4 | ✅ |
| 21 | RiskEngine isolation | 5 | ✅ |
| 22 | RiskAssessment isolation | 3 | ✅ |
| 23 | Alert isolation | 3 | ✅ |
| 24 | no database mutation | 3 | ✅ |
| 25 | API response contract | 4 | ✅ |
| 26 | historical evidence handling | 3 | ✅ |
| 27 | parcel aggregation | 4 | ✅ |

The quality functions are PURE — no DB, no network, no AI. Tests call
them directly with stub inputs. No async fixtures needed (fast: 81
tests in <0.2s).

### Existing tests untouched

- Layer 0-4 tests: 325 — still pass.
- Layer 5 Step 1 tests: 21 — still pass.
- Layer 5 Step 2 tests: 75 — still pass.
- Layer 5 Step 3 tests: 74 — still pass.
- Layer 5 Step 4 frontend tests: 84 — still pass.

---

## 16. PostgreSQL Verification

Ran `scripts/verify_layer5_step5_postgres.py` against the live
PostgreSQL 15.10 instance.

### Baseline (before any operations)

```
parcels            = 18
risk_assessments   = 55
alerts             = 25
audit_logs         = 36
document_evidence  = 0
PARC001 risk_score = 15
```

### After persist (one evidence row + one audit_log)

```
parcels            = 18  (delta=+0)
risk_assessments   = 55  (delta=+0)
alerts             = 25  (delta=+0)
audit_logs         = 37  (delta=+1)  ← expected
document_evidence  = 1   (delta=+1)  ← expected
```

### After quality retrieval (3 GET operations)

```
✓ parcels              quality_delta=+0
✓ risk_assessments     quality_delta=+0
✓ alerts               quality_delta=+0
✓ audit_logs           quality_delta=+0
✓ document_evidence    quality_delta=+0
```

**Quality retrieval causes ZERO database mutations.** This is the
core guarantee of Step 5.

### Quality snapshot output

```
evidence_id      = 26
version          = 1
provider         = pdf-text
confidence       = 0.95
validation       = valid
field_compl      = 1.0
provenance_compl = 1.0
quality_status   = high
```

### Parcel-level summary

```
total_documents          = 1
documents_with_evidence  = 1
documents_valid          = 1
average_confidence       = 0.95
quality_status_counts    = {high: 1, medium: 0, low: 0, insufficient: 0}
```

### Privacy scan (live)

```
PASS — no sensitive patterns in any quality snapshot or parcel summary.
```

### Historical evidence

```
PASS — re-fetching the same evidence_id returns identical quality dimensions.
```

### Final verdict

```
FINAL: PASS
```

---

## 17. Regression

```
Backend pytest:  576 passed   (325 Layer 0-4 + 21 Step 1 + 75 Step 2 + 74 Step 3 + 81 Step 5)
Frontend tests:  84 passed   (no change — Step 5 is backend-only)
mypy:            Success: no issues found in 71 source files
black --check:   All done — 97 files unchanged
ruff (new code): All checks passed
tsc --noEmit:    no errors
next lint:       No ESLint warnings or errors
next build:      All 4 routes compile
```

Comparison to Layer 5 / Step 4 baseline:

| Metric | Step 4 baseline | Step 5 |
|---|---|---|
| Backend tests | 495 | 576 (+81) |
| Frontend tests | 84 | 84 (no change) |
| mypy files | 68 | 71 (+3: evidence_quality, evidence_quality_service, evidence_quality endpoint) |
| black files | 93 | 97 (+4) |
| Routes | 36 | 39 (+3: quality endpoints) |
| DB tables | 15 | 15 (no change — zero migrations) |

---

## 18. Performance

### No N+1 queries

The parcel quality endpoint uses the same 2-query pattern as Step 3's
`get_parcel_evidence`:

1. `SELECT documents WHERE parcel_id = ?`
2. `SELECT document_evidence WHERE document_id IN (?, ?, ...)`

Quality calculation is done in-memory (pure functions) — no
additional DB queries.

### No repeated calculation

Each GET request computes quality once per evidence row. There is no
caching layer, but the calculation is sub-millisecond (pure Python
arithmetic on a small dict).

### No polling

The quality endpoints are request/response. No background loops, no
intervals, no SSE/WebSocket.

### No DB mutation during GET

Verified by source inspection + by the PostgreSQL verification
script. Every table count is unchanged between `after_persist` and
`after_quality`.

### Efficient aggregation

The parcel summary aggregates in a single pass over the snapshots
list — O(N) where N is the number of documents with evidence. No
nested loops.

---

## 19. Files Created

| Path | Purpose |
|---|---|
| `backend/app/intelligence/evidence_quality.py` | Pure functions: `calculate_field_completeness`, `calculate_provenance_completeness`, `derive_quality_status`, `assess_evidence_quality`, `assess_parcel_evidence_quality`. Pydantic schemas: `EvidenceQualitySnapshot`, `ParcelEvidenceQualitySummary`, `EvidenceQualityDimensions`. |
| `backend/app/intelligence/evidence_quality_service.py` | `EvidenceQualityService` — read-only DB wrapper. `get_latest_quality`, `get_quality_by_evidence_id`, `get_parcel_quality`. |
| `backend/app/api/v1/endpoints/evidence_quality.py` | Three GET endpoints: `/documents/{id}/evidence/latest/quality`, `/documents/{id}/evidence/{evidence_id}/quality`, `/parcels/{id}/evidence/quality`. |
| `backend/tests/test_layer5_step5_evidence_quality.py` | 81 focused tests covering all 27 required test groups. |
| `scripts/verify_layer5_step5_postgres.py` | Real PostgreSQL verification — proves zero DB mutation + risk isolation. |
| `docs/LAYER5_STEP5_EVIDENCE_QUALITY_IMPLEMENTATION_REPORT.md` | This report. |

---

## 20. Files Modified

| Path | Change |
|---|---|
| `backend/app/api/v1/api.py` | Imported `evidence_quality` endpoint module; registered its router under `/api/v1` with tag `evidence-quality`. |

**The RiskEngine, RiskAssessment, Alert, AuditLog, Document, and
DocumentEvidence models are unchanged. No migrations. No new database
tables. No frontend changes.**

---

## 21. Known Limitations

1. **Quality is computed on-demand, not cached.** Every GET request
   recomputes from the evidence row. This is intentional (immutability
   guarantee) but means the calculation cost is paid per request. For
   high-traffic scenarios, a future step could add a materialized view
   or cache — but that would require a schema change and is explicitly
   out of scope for Step 5.

2. **The quality thresholds (0.85 / 0.60 / 0.30) are documented but
   not configurable.** They live as constants in `evidence_quality.py`.
   A future step can move them to `config.py` if runtime tuning is
   needed.

3. **The parcel quality endpoint does not paginate.** For parcels with
   hundreds of documents, the response includes all snapshots. A
   future step can add `skip`/`limit` if needed.

4. **The frontend does not yet display quality.** Step 4's UI shows
   the evidence detail but not the quality snapshot. A future step
   can extend `EvidenceDetail` to render the quality dimensions.

5. **The quality contract is intended for a future RiskEngine
   consumer, but that consumer does not exist yet.** Step 5 produces
   the contract; the integration is a separate future step.

6. **`assessed_at` is recomputed on every request.** Two calls to
   `get_quality_by_evidence_id` for the same row will produce
   identical quality dimensions but different `assessed_at` timestamps.
   This is documented behavior — the timestamp reflects when the
   quality was calculated, not when the evidence was created.

7. **The `validation_errors` list is passed through verbatim.** The
   quality layer does not filter or reinterpret the errors. If the
   validator produced an error message containing PII (unlikely, but
   possible in a future extractor change), it would appear in the
   snapshot. The current backend validator does not produce such
   messages — verified by source inspection.

8. **No "stale evidence" detection.** The quality layer does not
   flag evidence that is older than N days. A future step could add
   a freshness dimension if needed (the spec mentioned "evidence
   freshness where a valid timestamp exists" — `extracted_at` is
   available, but no threshold is defined; per the spec's "STOP and
   document" rule, we did not invent one).

---

## 22. Final PASS / BLOCKED Status

### PASS criteria — all met:

- ✅ Evidence quality is deterministic (pure functions, same input → same output)
- ✅ Quality uses only existing evidence (no new schema, no new columns)
- ✅ No unsupported inference exists (no LLM, no AI, no fabrication)
- ✅ No sensitive identifiers are exposed (snapshot excludes extracted_text, fields, source_text)
- ✅ Provenance is handled honestly (null page is legitimate, never fabricated)
- ✅ Validation semantics remain unchanged (passed through verbatim, not reinterpreted)
- ✅ Evidence versions remain immutable (quality is read-only, no DB writes)
- ✅ API contract is structured and documented (EvidenceQualitySnapshot + ParcelEvidenceQualitySummary)
- ✅ No unnecessary DB schema change occurs (0 migrations, 0 new tables, 0 new columns)
- ✅ RiskEngine is untouched (source-level + behavioral + live PG verification)
- ✅ RiskAssessment is untouched (count 55 → 55)
- ✅ Alerts are untouched (count 25 → 25)
- ✅ parcel risk_score is untouched (PARC001: 15 → 15)
- ✅ Existing Layer 5 APIs remain compatible (all Step 1-4 endpoints unchanged)
- ✅ All tests pass (576 backend + 84 frontend)
- ✅ Full regression passes (mypy, black, ruff, tsc, lint, build all clean)
- ✅ PostgreSQL verification passes (zero DB mutation from quality retrieval)
- ✅ Privacy scan passes (no sensitive patterns in any response)
- ✅ Lint/type/build checks pass (mypy clean, black clean, ruff clean, tsc clean, lint clean, build clean)

### STATUS: ✅ PASS

---

**STOPPING HERE. DO NOT START LAYER 5 STEP 6.**
