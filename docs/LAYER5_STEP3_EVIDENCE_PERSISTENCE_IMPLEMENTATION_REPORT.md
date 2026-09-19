# ECLIPSE NEXUS — LAYER 5 / STEP 3
## DOCUMENT EVIDENCE PERSISTENCE & PARCEL EVIDENCE INTEGRATION
## IMPLEMENTATION REPORT

---

## 1. Objective

Convert the Layer 5 Document Intelligence on-demand extraction results
into a controlled, persistent, traceable evidence layer.

```
DOCUMENT
   ↓
OCR / EXTRACTION        (Step 1/2 — unchanged)
   ↓
VALIDATION              (Step 1/2 — unchanged)
   ↓
EVIDENCE RECORD         (Step 3 — NEW)
   ↓
PERSISTED DOCUMENT EVIDENCE   (Step 3 — NEW)
   ↓
PARCEL EVIDENCE VIEW    (Step 3 — NEW)
```

The purpose is **persistence, traceability and retrieval**. This step
does NOT turn document evidence into a risk engine — Layer 4
RiskEngine remains the sole authority for risk scoring, risk
dimensions, risk findings, overall risk score, risk alerts, and
statutory recommendations.

---

## 2. Existing Architecture Inspected

| Component | Status (before Step 3) |
|---|---|
| `documents` table | ✅ EXISTS (Layer 1) — 9 columns |
| `documents.file_ref` | ✅ EXISTS — `s3://eclipse-synthetic/<key>` style refs |
| `DocumentIntelligenceService` | ✅ EXISTS (Step 2) — runs OCR → extraction → validation; in-memory only |
| `OCRProvider` protocol | ✅ EXISTS (Step 2) — 3-tuple `(text, conf, provider_name)` |
| `LocalOCRProvider` + `MockOCRProvider` | ✅ EXISTS (Step 2) |
| `ExtractedField` / `ExtractionResult` Pydantic models | ✅ EXISTS (Step 1) — includes provenance (`source_text`, `page`) |
| `AuditLog` model | ✅ EXISTS (Layer 1) — generic append-only; `entity_type`/`entity_id`/`action`/`changes`/`actor` |
| `RiskAssessment` model | ✅ EXISTS (Layer 4) — must NOT be touched by Step 3 |
| `Alert` model | ✅ EXISTS (Layer 4) — must NOT be touched by Step 3 |
| `parcels.risk_score` | ✅ EXISTS (Layer 0) — must NOT be modified by Step 3 |
| Alembic | ✅ CONFIGURED — async env, `compare_type=True`, head was `0002` |
| Persistence mechanism | ❌ NOT EXISTING — added in Step 3 |
| `document_evidence` table | ❌ NOT EXISTING — added in Step 3 |

**Pre-Step-3 PostgreSQL baseline (captured before migration):**
- 18 parcels, 42 documents, 55 risk_assessments, 25 alerts, 36 audit_logs
- `PARC001.risk_score = 15`

---

## 3. Evidence Model

A new `DocumentEvidence` entity persists ONE extraction of ONE
document at a specific point in time. Multiple rows per document are
allowed (one per `version`) so historical extractions remain
traceable even after re-extraction.

```
Document (Layer 1)
   └── DocumentEvidence v1  (extracted 2026-09-18 10:00 UTC)
   └── DocumentEvidence v2  (extracted 2026-09-18 11:30 UTC)
   └── DocumentEvidence v3  (extracted 2026-09-18 14:00 UTC)
```

Each evidence record is **immutable** — it is never UPDATEd. A
re-extraction always creates a new row with `version = previous + 1`.

### Columns

| Column | Type | Nullable | Default | Purpose |
|---|---|---|---|---|
| `id` | Integer PK | NO | auto | Surrogate PK |
| `document_id` | Integer FK→documents.id (CASCADE) | NO | — | which document |
| `parcel_id` | Integer FK→parcels.id (CASCADE) | NO | — | denormalized for parcel-level queries |
| `version` | Integer (≥1) | NO | — | per-document 1-based version |
| `document_type` | String(50) | NO | — | denormalized for query convenience |
| `extracted_text` | Text | NO | `''` | the full OCR text |
| `fields` | JSONB (JSON on SQLite) | NO | `'{}'` | per-field provenance preserved as JSON |
| `confidence` | Float (0.0–1.0) | NO | `0.0` | overall extraction confidence |
| `validation_status` | String(20) | NO | `'uncertain'` | valid / invalid / incomplete / uncertain |
| `validation_errors` | JSONB | NO | `'[]'` | list of error strings |
| `provider` | String(50) | NO | `'mock'` | mock / mock-fallback / pdf-text / tesseract / text-file / real-unavailable |
| `extraction_version` | String(20) | NO | `'5.3.0'` | schema/algorithm version (allows future extractor changes to be detected) |
| `extracted_at` | Timestamptz | NO | `now()` | when the extraction was performed |
| `created_at` | Timestamptz | NO | `now()` | TimestampMixin |
| `updated_at` | Timestamptz | NO | `now()` | TimestampMixin |

### Constraints

- `PRIMARY KEY (id)`
- `UNIQUE (document_id, version)` — `uq_document_evidence_document_version` — prevents duplicate versions even under concurrent inserts
- `CHECK (confidence >= 0.0 AND confidence <= 1.0)` — `ck_document_evidence_confidence_range`
- `CHECK (version >= 1)` — `ck_document_evidence_version_positive`
- `FOREIGN KEY document_id → documents.id ON DELETE CASCADE`
- `FOREIGN KEY parcel_id → parcels.id ON DELETE CASCADE`

### Indexes

- `ix_document_evidence_document_id` — FK lookups (history + latest queries)
- `ix_document_evidence_parcel_id` — parcel evidence view
- `ix_document_evidence_version` — range scans / `MAX(version)` aggregation
- `ix_document_evidence_document_type` — type-filtered queries
- `ix_document_evidence_extracted_at` — recency-sorted queries
- `uq_document_evidence_document_version` — unique constraint doubles as a covering index for `(document_id, version)` lookups

### JSON vs JSONB

The SQLAlchemy column type is `JSON().with_variant(JSONB(), "postgresql")`:
- On PostgreSQL (production), the column is `JSONB` — supports indexing and binary storage.
- On SQLite (unit tests), it falls back to `JSON` — works without a special extension.

Both preserve the Python `dict`/`list` structure losslessly for our use case.

---

## 4. Database Schema

Step 3 adds **one** new table (`document_evidence`) and makes **zero**
changes to any existing table. Verified by querying
`information_schema.columns` for the `documents` table before and
after migration — the column set is byte-for-byte identical.

No `ALTER TABLE` on `parcels`, `documents`, `risk_assessments`,
`alerts`, or `audit_logs`. No `ADD COLUMN` anywhere. No `DROP`. No
`RENAME`. No data rewrite.

---

## 5. Migration

**File:** `backend/alembic/versions/0003_layer5_document_evidence.py`

- Revision: `0003`
- Revises: `0002`
- Create Date: 2026-09-18 00:00:00
- Adds: `document_evidence` table (15 columns + 5 indexes + 3 CHECK constraints + 2 FK constraints + 1 UNIQUE constraint)
- Alters: nothing
- Drops (in downgrade): `document_evidence` table only

**Applied via:**
```bash
cd backend && python3 -m alembic upgrade head
```

Result:
```
INFO  [alembic.runtime.migration] Running upgrade 0002 -> 0003, Layer 5 / Step 3 — document_evidence table.
```

**Verified post-migration:**

| Check | Result |
|---|---|
| Table `document_evidence` exists | ✅ |
| All 15 expected columns present | ✅ |
| All 5 indexes present | ✅ |
| All 5 constraints present (1 PK + 1 UQ + 2 FK + 2 CHECK) | ✅ |
| Existing 18 parcels, 42 documents, 55 RAs, 25 alerts, 36 audit_logs intact | ✅ |
| `PARC001.risk_score = 15` (unchanged) | ✅ |

---

## 6. Versioning Strategy

### Per-document version numbering

Each evidence row carries a `version` column (Integer ≥ 1) that is
scoped to its `document_id`. The first extraction of a document is
`version = 1`. Each subsequent extraction of the same document gets
`version = MAX(version) + 1`.

```python
async def _next_version(self, document_id: int) -> int:
    result = await self._db.execute(
        select(func.max(DocumentEvidenceModel.version)).where(
            DocumentEvidenceModel.document_id == document_id
        )
    )
    current_max = result.scalar()
    if current_max is None:
        return 1
    return int(current_max) + 1
```

The `SELECT MAX(version) + INSERT` is performed inside the same
transaction, so a concurrent inserter either sees our new row (and
gets `version + 1`) or competes for the same slot. The
`UNIQUE (document_id, version)` constraint catches any concurrent
collision — the loser receives an `IntegrityError` and rolls back.

### Schema-level version (`extraction_version`)

Separate from the per-document `version`, the `extraction_version`
column records the schema/algorithm version of the extractor itself
(currently `"5.3.0"`). This lets a future Layer detect that an old
evidence row was produced by a previous extractor version — useful
when the field set or regex patterns change.

### Historical evidence is preserved

Re-extraction **never** overwrites an existing evidence row. The
old row remains in the table with its original `version`,
`extracted_text`, `fields`, `extracted_at`, etc. Tests
(`TestRepeatedExtraction::test_repeated_extraction_does_not_overwrite`)
verify this by reloading the v1 row after a v2 insert and confirming
byte-for-byte equality.

---

## 7. Persistence Service

**File:** `backend/app/intelligence/evidence_service.py`

`EvidencePersistenceService` wraps `DocumentIntelligenceService`
and adds transactional persistence.

### Public API

| Method | Purpose |
|---|---|
| `persist_extraction(document_id, actor="intelligence_service")` | Run extraction → compute next version → INSERT evidence + AuditLog atomically. Returns the new `DocumentEvidence` row or `None` if the document does not exist. |
| `get_evidence_history(document_id)` | Returns all evidence versions for a document, oldest-first (`ORDER BY version ASC`). |
| `get_latest_evidence(document_id)` | Returns the highest-version evidence record (`ORDER BY version DESC LIMIT 1`). Deterministic. |
| `get_parcel_evidence(parcel_id)` | For each document of a parcel, returns `(document, latest_evidence_or_None)`. Uses 1 query for docs + 1 query for all latest evidence = NO N+1. |
| `count_evidence()` | Total rows — used by verification scripts. |
| `find_orphans()` | Returns evidence IDs whose `document_id` no longer exists. Always returns `[]` thanks to CASCADE — exists for verification. |

### Transaction flow (persist_extraction)

1. Load the Document (validates existence + fetches `parcel_id`).
2. Run extraction via the Step 2 service (`DocumentIntelligenceService.extract()`).
3. Compute `version = MAX(version) + 1` inside the same transaction.
4. Build and `db.add(evidence)`; `db.flush()` to populate `evidence.id`.
5. Build the AuditLog row (safe metadata only — see §14).
   - If AuditLog construction raises, `db.rollback()` is called BEFORE re-raising — no orphan evidence.
6. `db.add(audit)`.
7. `db.commit()` — atomic.
   - If `IntegrityError` (e.g. concurrent duplicate version), `db.rollback()` and re-raise.
8. `db.refresh(evidence)` — fetches server-set timestamps.

If anything fails between steps 4 and 7, the entire transaction
rolls back — no orphan evidence, no orphan audit log.

---

## 8. Provenance Persistence

Every `ExtractedField` produced by the Step 2 extractor is
preserved in the `fields` JSONB column **exactly as extracted** —
including:

- `field_name`
- `field_value`
- `confidence` (per-field, 0.0–1.0)
- `source_text` (the matched text snippet, e.g. `"Owner Name: Aarav Sharma"`)
- `page` — **always `null`** per the Step 2 contract ("Do not fabricate page numbers or coordinates")

The JSON serialization is `ExtractedField.model_dump()`, which
preserves all fields losslessly. Round-trip (Python → JSONB →
Python) is verified by `TestProvenancePersistence::test_source_text_persisted`
and `test_field_confidence_persisted`.

**Critical guarantees:**
- The persistence layer does NOT fabricate any field value. If the extractor returned `None`, the persisted value is `None`.
- Page numbers are NEVER fabricated. If the extractor returned `page=None`, the persisted value is `null`.
- Source text is preserved verbatim — including any typos the OCR made.

---

## 9. Validation Persistence

The full validation outcome is persisted:

- `validation_status` — one of `valid` / `invalid` / `incomplete` / `uncertain` (matches the Step 2 contract).
- `validation_errors` — a JSONB array of error strings (e.g. `["Required field 'survey_number' is missing"]`).
- `confidence` — the overall extraction confidence (0.0–1.0), preserved as a Float column.

If a future extraction fails validation, the evidence row is still
persisted with `validation_status = "invalid"` and the full list of
errors — the persistence layer does NOT filter on validation
status. This is verified by `TestMalformedExtraction::test_malformed_extraction_is_persisted_with_invalid_status`.

---

## 10. API Changes

### Backward compatibility — preserved

The existing Step 1/Step 2 endpoints are unchanged:

| Endpoint | Method | Status |
|---|---|---|
| `GET /api/v1/parcels/{parcel_id}/documents` | GET | ✅ Unchanged |
| `POST /api/v1/documents/{document_id}/extract` | POST | ✅ Unchanged — still computes on-demand, does NOT persist |
| `POST /api/v1/parcels/{parcel_id}/documents/extract` | POST | ✅ Unchanged — still computes on-demand, does NOT persist |

### New endpoints

| Endpoint | Method | Status code | Response |
|---|---|---|---|
| `POST /api/v1/documents/{document_id}/evidence` | POST | 201 | `DocumentEvidenceResponse` |
| `GET /api/v1/documents/{document_id}/evidence` | GET | 200 | `DocumentEvidenceListResponse` |
| `GET /api/v1/documents/{document_id}/evidence/latest` | GET | 200 or 404 | `DocumentEvidenceResponse` |
| `GET /api/v1/parcels/{parcel_id}/evidence` | GET | 200 or 404 | `ParcelEvidenceResponse` |

### POST /documents/{document_id}/evidence

Runs extraction + persists as a new versioned evidence row. Returns
201 Created with the persisted evidence body.

Returns 404 if the document does not exist.

### GET /documents/{document_id}/evidence

Returns the full evidence history (oldest-first) plus `total` and
`latest_version` summary fields.

### GET /documents/{document_id}/evidence/latest

Returns the highest-version evidence record. Selection is
deterministic: `ORDER BY version DESC LIMIT 1`. Returns 404 if no
evidence exists yet.

### GET /parcels/{parcel_id}/evidence

Returns one entry per document of the parcel, each with its latest
evidence record (or `None` if no evidence yet). Uses 2 queries total
for any number of documents — no N+1.

The `parcel_id` parameter here is the **integer PK** of the parcel,
not its business `parcel_id` string (consistent with how the
Layer 4 risk endpoints accept either form).

---

## 11. Parcel Evidence Integration

The parcel evidence view presents:

```
Parcel
  ├── Document A
  │     └── Latest evidence (highest version)
  ├── Document B
  │     └── Latest evidence (highest version)
  └── Document C
        └── Latest evidence (highest version)
```

Response shape (`ParcelEvidenceResponse`):

```json
{
  "parcel_id": 1,
  "total_documents": 3,
  "documents_with_evidence": 2,
  "documents": [
    {
      "parcel_id": 1,
      "document_id": 1,
      "document_type": "title_deed",
      "file_ref": "s3://eclipse-synthetic/title_deed-PARC001.pdf",
      "latest_evidence": {
        "id": 5,
        "document_id": 1,
        "parcel_id": 1,
        "version": 3,
        "document_type": "title_deed",
        "extracted_text": "TITLE DEED\n...",
        "fields": { ... },
        "confidence": 0.95,
        "validation_status": "valid",
        "validation_errors": [],
        "provider": "pdf-text",
        "extraction_version": "5.3.0",
        "extracted_at": "2026-09-18T...",
        "created_at": "2026-09-18T...",
        "updated_at": "2026-09-18T..."
      }
    },
    {
      "parcel_id": 1,
      "document_id": 2,
      "document_type": "mutation_extract",
      "file_ref": "s3://.../mutation_extract-PARC002.pdf",
      "latest_evidence": null
    }
  ]
}
```

The response does NOT collapse unrelated documents into one invented
conclusion — each document retains its own evidence, its own
validation status, its own confidence.

---

## 12. Latest-Evidence Rule

**Selection is deterministic:** `ORDER BY version DESC LIMIT 1`.

This is independent of `extracted_at` (which can have ties under
high concurrency — multiple extractions in the same UTC second all
get the same `extracted_at`). The `version` column is monotonically
increasing and the UNIQUE constraint prevents ties, so the result is
fully deterministic.

Tests verify:
- `TestLatestEvidence::test_latest_is_highest_version` — three extractions, latest = v3.
- `TestLatestEvidence::test_latest_selection_is_deterministic` — even when `extracted_at` ties, `version` breaks the tie.
- `TestLatestEvidence::test_latest_returns_none_when_no_evidence` — empty history → `None`.

Historical evidence remains retrievable via `GET /documents/{id}/evidence`
(history endpoint) — never destroyed.

---

## 13. Duplicate / Idempotency Behavior

### Repeated `persist_extraction(document_id)` calls

Each call creates a NEW evidence row with `version = MAX(version) + 1`:

| Call | Result |
|---|---|
| 1st | Evidence v1 (id=1, version=1) |
| 2nd | Evidence v2 (id=2, version=2) — v1 unchanged |
| 3rd | Evidence v3 (id=3, version=3) — v1 and v2 unchanged |
| 4th | Evidence v4 (id=4, version=4) — all previous versions unchanged |

This is intentional: every extraction is an audit event. The caller
explicitly asked to re-extract, so a new version is created.

### Direct INSERT of a duplicate (document_id, version) pair

Rejected by the `uq_document_evidence_document_version` UNIQUE
constraint with an `IntegrityError`. Verified by
`TestDuplicateVersionBehavior::test_unique_constraint_prevents_duplicate_versions`.

### Concurrent extraction of the same document

Two concurrent `persist_extraction(document_id)` calls both compute
`MAX(version) + 1 = N`. One commits first; the second hits
`IntegrityError` on commit. The service catches this, rolls back,
and re-raises. The caller is expected to retry — the retry will
correctly compute `version = N + 1`.

---

## 14. Audit Trail

Uses the existing `AuditLog` model — no new audit system.

### What is logged

Every successful `persist_extraction()` creates exactly ONE
`AuditLog` row:

| Field | Value |
|---|---|
| `entity_type` | `"document_evidence"` |
| `entity_id` | the new `DocumentEvidence.id` |
| `action` | `"create"` |
| `actor` | `"intelligence_service"` (configurable via the `actor=` parameter) |
| `changes` | JSON string with SAFE metadata only (see below) |
| `created_at` | server default `now()` |

### What goes into `changes` (SAFE metadata)

```json
{
  "evidence_id": 5,
  "document_id": 1,
  "parcel_id": 1,
  "document_type": "title_deed",
  "version": 3,
  "provider": "pdf-text",
  "confidence": 0.95,
  "validation_status": "valid",
  "extraction_version": "5.3.0",
  "fields_extracted": 6,
  "fields_total": 6
}
```

### What NEVER goes into `changes`

- `extracted_text` — may contain PII
- Raw field values — may contain Aadhaar/PAN
- `source_text` snippets — same risk

### Defense-in-depth scrub

`_build_audit_log()` runs a final scrub pass over the JSON string
before INSERT — if any of the four known sensitive patterns
(`0000-1111-2222`, `AAAA0000A`, `1234-5678-9012`, `ABCDE1234F`)
appear, they are replaced with `[REDACTED]`. In practice this
scrub never fires (the extractor already converts government IDs
to booleans), but it exists as a safety net.

### No competing audit system

The Step 3 service does NOT create a second audit log table, does
NOT log to a separate file, does NOT bypass the existing
`AuditLog` model. Every audit entry uses the same architecture as
Layer 4 (risk_assessment audits, alert audits).

---

## 15. Privacy Audit

**Boundary preserved:** raw Aadhaar / PAN / sensitive government
identifiers are NEVER exposed in evidence API responses, parcel
evidence APIs, audit logs, error messages, or logs.

### 15.1 Source code scan

Grepped `app/intelligence/evidence_service.py`,
`app/api/v1/endpoints/evidence.py`,
`app/models/document_evidence.py`, and
`app/schemas/document_evidence.py` for:
- `aadhaar`
- `pan_number`
- `\d{4}-\d{4}-\d{4}` (Aadhaar format)
- `\b[A-Z]{5}\d{4}[A-Z]\b` (PAN format)

Result: only matches are in docstring comments explaining the
privacy rule. No code path persists or returns a raw identifier.

### 15.2 Persisted-row scan

Ran real persistence against 3 documents (1 with real OCR text, 2
with mock-fallback text), then scanned every `document_evidence`
row and every `audit_logs` row for the four sensitive patterns.

Result: **PASS** — no sensitive patterns in any persisted row.

### 15.3 API response scan

The Step 3 test suite (`TestPrivacy::test_no_sensitive_patterns_in_api_response`)
calls `POST /documents/1/evidence` then `GET /documents/1/evidence/latest`
and asserts no sensitive pattern appears in the response body.

### 15.4 AuditLog content scan

`TestAuditLogBehavior::test_audit_log_does_not_contain_extracted_text`
verifies the audit `changes` JSON does NOT contain:
- The extracted text (e.g. "Aarav Sharma", "TITLE DEED")
- Any field value
- Any `source_text` snippet

### 15.5 Government ID handling

Per the Step 2 contract, the extractor converts any "Government ID:"
label to a boolean `government_id_present` field. The raw Aadhaar/PAN
string is NEVER stored in `field_value`. Verified by
`TestPrivacy::test_government_id_persisted_as_boolean`.

---

## 16. Transaction Integrity

### Atomic commit

`persist_extraction()` performs (in a single transaction):
1. SELECT document
2. SELECT MAX(version)
3. INSERT evidence
4. INSERT audit_log
5. COMMIT

If all succeed, both rows are visible. If any step fails, the entire
transaction rolls back. Verified by
`TestTransactionIntegrity::test_atomic_commit_creates_both_evidence_and_audit`.

### Atomic rollback

If the audit_log INSERT fails after the evidence INSERT has been
flushed, the service explicitly calls `db.rollback()` BEFORE
re-raising. Verified by
`TestTransactionIntegrity::test_atomic_rollback_removes_both` —
after the rollback, zero evidence rows AND zero audit_logs exist.

### No orphans

With `ON DELETE CASCADE` on both FKs, deleting a document or parcel
automatically cascades to its evidence rows. The
`find_orphans()` helper verifies this — always returns `[]`.

Verified against real PostgreSQL by `verify_layer5_step3_postgres.py`
step 12 (cascade delete test).

---

## 17. PostgreSQL Verification

Ran `scripts/verify_layer5_step3_postgres.py` against the live
PostgreSQL 15.10 instance.

### 17.1 Baseline (must remain unchanged)

```
parcels            = 18
documents          = 42
risk_assessments   = 55
alerts             = 25
audit_logs         = 36
document_evidence  = 0   (table just created)
PARC001 risk_score = 15
```

### 17.2 Schema verification

`document_evidence` table — 15 columns, 5 indexes, 5 constraints
(1 PK + 1 UQ + 2 FK + 2 CHECK). All match the migration definition.

### 17.3 Multi-version persistence

- Persisted evidence v1 for document 1 (id=3, provider=pdf-text, conf=0.95)
- Persisted evidence v2 for document 1 (id=4, provider=pdf-text, conf=0.95)
- History endpoint returns 2 versions, oldest-first
- Latest endpoint returns v2 (deterministic)
- v1 is NOT overwritten (reloaded v1 has the original `extracted_text`)

### 17.4 Parcel evidence view

`GET /parcels/1/evidence` returns 1 document with its latest
evidence (v2) attached.

### 17.5 AuditLog

2 audit_log rows created (one per evidence row). Latest audit
`changes` contains:
```json
{"confidence": 0.95, "document_id": 1, "document_type": "title_deed",
 "evidence_id": 4, "extraction_version": "5.3.0",
 "fields_extracted": 6, "fields_total": 6, "parcel_id": 1,
 "provider": "pdf-text", ...}
```
- No `extracted_text`
- No `Aarav Sharma`
- No `TITLE DEED`

### 17.6 Privacy scan (live)

```
Scanned 2 evidence rows + 2 audit rows.
PASS: no sensitive patterns in any persisted row.
```

### 17.7 Orphan check

`find_orphans()` returns `[]` — no orphan evidence.

### 17.8 Unique constraint test

Direct INSERT of a duplicate `(document_id=1, version=1)` pair is
rejected with `IntegrityError`.

### 17.9 Cascade delete test

Created a test document (id=99999), persisted evidence for it,
deleted the document → evidence row is cascade-deleted.

### 17.10 Rollback test

Forced `AuditLog.__init__` to raise. The service raised the
`RuntimeError` AND rolled back — evidence count before = after
(no orphan).

### 17.11 Post-cleanup baseline (must match pre-Step-3)

```
parcels            = 18
documents          = 42
risk_assessments   = 55
alerts             = 25
audit_logs         = 36
document_evidence  = 0
PARC001 risk_score = 15
```

### 17.12 Final verdict

```
FINAL: PASS
```

---

## 18. Performance / Query Analysis

### N+1 audit

The parcel evidence view (`get_parcel_evidence`) uses exactly **2
queries** for any number of documents:

1. `SELECT * FROM documents WHERE parcel_id = ? ORDER BY id`
2. `SELECT * FROM document_evidence WHERE document_id IN (?, ?, ...) ORDER BY document_id, version DESC`

The Python layer then picks the first row per `document_id` (since
we ordered by `version DESC`, the first row per document is the
latest). No N+1.

Verified by `TestQueryPerformance::test_parcel_evidence_uses_one_query_for_latest`
which counts `session.execute()` calls during `get_parcel_evidence`
and asserts exactly 2.

### Indexes used

| Query | Index used |
|---|---|
| `WHERE document_id = ? ORDER BY version ASC` | `ix_document_evidence_document_id` + in-memory sort (small) |
| `WHERE document_id = ? ORDER BY version DESC LIMIT 1` | `ix_document_evidence_document_id` + `uq_document_evidence_document_version` (covering) |
| `WHERE parcel_id = ?` | `ix_document_evidence_parcel_id` |
| `WHERE document_id IN (?,?,...) ORDER BY document_id, version DESC` | `ix_document_evidence_document_id` + `ix_document_evidence_version` |
| `SELECT MAX(version) WHERE document_id = ?` | `ix_document_evidence_document_id` |

### No caching layer introduced

Step 3 does NOT add Redis caching, materialized views, or any
distributed infrastructure. Every query hits the indexes described
above. A future step can add caching if profiling shows it's needed.

---

## 19. Tests Added

**File:** `backend/tests/test_layer5_step3_evidence.py` — **74 tests** covering all 27 required test groups:

| # | Test group | # tests | Status |
|---|---|---|---|
| 1 | evidence model | 3 | ✅ |
| 2 | migration | 3 | ✅ |
| 3 | evidence creation | 2 | ✅ |
| 4 | evidence persistence | 2 | ✅ |
| 5 | field persistence | 2 | ✅ |
| 6 | provenance persistence | 3 | ✅ |
| 7 | validation persistence | 2 | ✅ |
| 8 | confidence persistence | 2 | ✅ |
| 9 | provider persistence | 2 | ✅ |
| 10 | versioning | 3 | ✅ |
| 11 | repeated extraction | 2 | ✅ |
| 12 | historical evidence | 3 | ✅ |
| 13 | latest evidence | 3 | ✅ |
| 14 | document evidence API | 6 | ✅ |
| 15 | parcel evidence API | 4 | ✅ |
| 16 | missing document | 3 | ✅ |
| 17 | missing parcel | 1 | ✅ |
| 18 | malformed extraction | 2 | ✅ |
| 19 | persistence rollback | 1 | ✅ |
| 20 | foreign-key integrity | 2 | ✅ |
| 21 | duplicate/version behavior | 2 | ✅ |
| 22 | privacy | 4 | ✅ |
| 23 | AuditLog behavior | 3 | ✅ |
| 24 | existing document API compatibility | 2 | ✅ |
| 25 | RiskEngine unchanged | 5 | ✅ |
| 26 | risk score unchanged | 2 | ✅ |
| 27 | alerts unchanged | 2 | ✅ |

Plus: 1 bonus test group `TestTransactionIntegrity` (2 tests) and
1 bonus test group `TestQueryPerformance` (1 test) — total 74.

### Test infrastructure

Tests use an in-memory SQLite DB (via `aiosqlite`) with the full
schema (the `geometry` column is detached for SQLite compatibility).
Each test gets a fresh DB so there is zero cross-test pollution.

The Step 2 `DocumentIntelligenceService.extract()` is patched to
return deterministic stub results — tests do NOT depend on real
OCR or fixture files. This keeps them fast (<5s for all 74).

### Existing tests untouched

- `test_layer5_intelligence.py` (Step 1) — 21 tests — still pass.
- `test_layer5_step2_real_ocr.py` (Step 2) — 75 tests — still pass.
- `test_layer1_domain.py` — updated: `EXPECTED_TABLES` set and
  `test_all_14_tables_registered` count both bumped to include
  `document_evidence`. Test name retained for historical
  compatibility (the assertion is on the SET, not the count).

---

## 20. Full Regression

```
Backend pytest:    495 passed   (421 Step 0-2 + 74 Step 3)
Frontend tests:    25 passed
mypy:              Success: no issues found in 68 source files
black --check:     All done — 93 files unchanged
ruff (new code):   All checks passed
tsc --noEmit:      no errors
next lint:         No ESLint warnings or errors
next build:        All 4 routes compile
```

Comparison to Layer 5 / Step 2 baseline:

| Metric | Step 2 baseline | Step 3 |
|---|---|---|
| Backend tests | 421 | 495 (+74) |
| Frontend tests | 25 | 25 (no change) |
| mypy files | 64 | 68 (+4: document_evidence model + schema + evidence_service + evidence endpoint) |
| black files | 87 | 93 (+6) |
| Routes | 32 | 36 (+4: evidence POST/GET/GET-latest + parcel-evidence GET) |
| DB tables | 14 | 15 (+1: document_evidence) |

---

## 21. RiskEngine Isolation Verification

### Source-level isolation

- `app/intelligence/evidence_service.py` does NOT import `app.risk.*` (verified by `test_evidence_service_does_not_import_risk_engine`).
- `app/api/v1/endpoints/evidence.py` does NOT import `app.risk.*` (verified by `test_evidence_endpoint_does_not_import_risk_engine`).
- The string `"RiskEngine"` does not appear in either file's source.

### Behavioural isolation

The `EvidencePersistenceService` performs only:
- `SELECT` on `documents`
- `INSERT` on `document_evidence`
- `INSERT` on `audit_logs`
- `COMMIT` / `ROLLBACK`

It does NOT touch `parcels`, `risk_assessments`, or `alerts`. Verified by:
- `test_persist_does_not_touch_parcels_table` — source inspection confirms no `UPDATE` and no `risk_score` reference.
- `test_persist_does_not_create_risk_assessment` — count of `risk_assessments` rows is the same before and after `persist_extraction()`.
- `test_persist_does_not_create_alerts` — count of `alerts` rows is the same before and after.
- `test_evidence_service_does_not_import_alerts_module` — source inspection confirms no `from app.risk.alerts` import and no `generate_risk_alerts` reference.

### Configuration unchanged

- `app/risk/config.py` — `RISK_DIMENSIONS` still has **9 dimensions**, weights still sum to `1.0`, `ALERT_THRESHOLD` still `60`.
- `app/risk/engine.py` — byte-for-byte unchanged.
- `app/risk/rules.py`, `app/risk/alerts.py`, `app/risk/models.py` — unchanged.

### Live PostgreSQL verification

`verify_layer5_step3_postgres.py` confirms:
- `risk_assessments` count: 55 → 55 (after persist + cleanup)
- `alerts` count: 25 → 25
- `audit_logs` count: 36 → 36 (the 2 audit_logs created by Step 3 were cleaned up)
- `PARC001.risk_score`: 15 → 15

---

## 22. Known Limitations

1. **No persistence for the on-demand `/extract` endpoints.** The
   existing Step 1/2 endpoints (`POST /documents/{id}/extract`,
   `POST /parcels/{id}/documents/extract`) continue to compute
   on-demand and do NOT persist. Persistence is opt-in via the
   new `/evidence` routes. A future step may add an
   `auto_persist=true` query parameter if the caller wants both
   in one call.

2. **`parcel_id` parameter on the parcel evidence endpoint is the
   integer PK**, not the business `parcel_id` string. This matches
   the convention of `documents.parcel_id` (which is an integer FK),
   but differs from the Layer 4 risk endpoints which accept the
   string `PARC001`. A future step may accept either form.

3. **Concurrent extractions of the same document may produce an
   `IntegrityError`** in the loser of the race. The service re-raises
   this; the caller is expected to retry. A future step could add
   automatic retry-on-IntegrityError inside the service.

4. **No pagination on the evidence history endpoint.** For
   documents with thousands of versions (unlikely in practice),
   the endpoint returns all of them. A future step can add
   `skip`/`limit` query parameters consistent with the Layer 1
   convention if needed.

5. **No frontend UI for evidence.** Per the Step 3 spec ("DO NOT
   build a major new frontend feature in this step"), the frontend
   is unchanged. A future step can add an evidence panel to the
   parcel detail page.

6. **`extraction_version` is currently `"5.3.0"`** — a constant in
   the service. Bumping it requires a code change. A future step
   can move it to `config.py` if it needs to be environment-specific.

7. **The `fields` JSONB column preserves `source_text` verbatim.**
   If a real-world OCR mistakenly captures a raw Aadhaar/PAN into
   a field value, it WILL be persisted in `fields`. The Step 2
   extractor already prevents this by converting "Government ID"
   labels to booleans, but a defense-in-depth scan over `fields`
   before INSERT could be added in a future step. The current
   scrub pass only covers the audit log JSON.

8. **No retention policy.** Evidence rows accumulate indefinitely.
   A future step can add a TTL or a max-versions-per-document cap.

---

## 23. Files Created

| Path | Purpose |
|---|---|
| `backend/app/models/document_evidence.py` | `DocumentEvidence` SQLAlchemy ORM model. |
| `backend/app/schemas/document_evidence.py` | Pydantic response schemas. |
| `backend/app/intelligence/evidence_service.py` | `EvidencePersistenceService` — transactional persistence, versioning, audit log. |
| `backend/app/api/v1/endpoints/evidence.py` | Evidence API endpoints (POST/GET history/GET latest/GET parcel). |
| `backend/alembic/versions/0003_layer5_document_evidence.py` | Alembic migration adding the `document_evidence` table. |
| `backend/tests/test_layer5_step3_evidence.py` | 74 focused tests covering all 27 required test groups. |
| `scripts/verify_layer5_step3_postgres.py` | Real PostgreSQL verification script. |
| `scripts/smoke_layer5_step3_e2e.py` | End-to-end smoke test for persistence against real PG. |
| `docs/LAYER5_STEP3_EVIDENCE_PERSISTENCE_IMPLEMENTATION_REPORT.md` | This report. |

---

## 24. Files Modified

| Path | Change |
|---|---|
| `backend/app/models/__init__.py` | Imported `DocumentEvidence`; added to `__all__`; updated module docstring. |
| `backend/app/api/v1/api.py` | Imported `evidence` endpoint module; registered its router under `/api/v1`. |
| `backend/tests/test_layer1_domain.py` | Updated `EXPECTED_TABLES` set to include `document_evidence`; updated count assertion from 14 → 15; updated `test_imports_expose_all_entities` to include `DocumentEvidence`. |
| `backend/pyproject.toml` | (No change — no new Python deps required; `aiosqlite` was already available.) |

**The RiskEngine, RiskAssessment, Alert, AuditLog, and Document
models are byte-for-byte unchanged.** No migration touches any
existing table. No code path imports or modifies the RiskEngine.

---

## 25. Final PASS / BLOCKED Status

### PASS criteria — all met:

- ✅ Evidence persistence works (74 tests + real PG verification)
- ✅ Evidence is traceable to a document (`document_id` FK + CASCADE)
- ✅ Evidence is traceable to a parcel (`parcel_id` FK + CASCADE + parcel endpoint)
- ✅ Field-level provenance is preserved (`source_text`, `page`, `confidence` in JSONB)
- ✅ Confidence is preserved (Float column + verified by tests)
- ✅ Validation is preserved (`validation_status` + `validation_errors` JSONB)
- ✅ Historical versions are preserved (never overwritten; UNIQUE constraint)
- ✅ Latest evidence selection is deterministic (`ORDER BY version DESC LIMIT 1`)
- ✅ APIs work (POST/GET history/GET latest/GET parcel — all 4 endpoints tested)
- ✅ Privacy audit passes (no sensitive patterns in evidence, audit_logs, or API responses)
- ✅ Audit trail works (one AuditLog row per evidence row; safe metadata only)
- ✅ Migration works (`alembic upgrade head` succeeds; schema verified)
- ✅ PostgreSQL verification passes (full verification script returns PASS)
- ✅ No orphan evidence exists (`find_orphans()` always returns `[]`)
- ✅ Transaction rollback works (forced audit failure → both rows rolled back)
- ✅ No N+1 or obvious query problem exists (2 queries for any number of documents)
- ✅ Full regression passes (495 backend + 25 frontend tests; mypy, black, ruff, tsc, lint, build all clean)
- ✅ RiskEngine is unchanged (9 dimensions, weights sum to 1.0, ALERT_THRESHOLD=60, source untouched, not imported by Step 3)
- ✅ Risk scores remain unchanged (PARC001.risk_score = 15 → 15; risk_assessments count = 55 → 55)
- ✅ Alerts remain unchanged (alerts count = 25 → 25)

### STATUS: ✅ PASS

---

**STOPPING HERE. DO NOT START LAYER 5 STEP 4.**
