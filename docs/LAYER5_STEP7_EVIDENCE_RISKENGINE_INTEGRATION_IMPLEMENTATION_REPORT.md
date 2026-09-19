# ECLIPSE NEXUS — LAYER 5 / STEP 7
## EVIDENCE → RISKENGINE INTEGRATION
## IMPLEMENTATION REPORT

---

## 1. Objective

Create a controlled, deterministic, auditable bridge between Layer 5
(persisted DocumentEvidence + EvidenceQuality) and Layer 4 (RiskEngine).
Evidence becomes an INPUT to the existing RiskEngine — the RiskEngine
remains the SINGLE AUTHORITATIVE risk calculator.

```
DOCUMENT → OCR → EXTRACTION → VALIDATION
   → PERSISTED DOCUMENT EVIDENCE → EVIDENCE QUALITY
   → CONTROLLED EVIDENCE ADAPTER          ← Step 7 (NEW)
   → EXISTING RISKENGINE
   → RISK ASSESSMENT → PARCEL RISK SCORE
   → ALERT GENERATION → AUDIT LOG
```

The adapter is the ONLY new bridge. It NEVER directly assigns
risk_score, risk_level, alert severity, statutory recommendation, or
acquisition decision.

---

## 2. Existing Architecture Inspected

| Component | Status | Integration point |
|---|---|---|
| `RiskEngine._collect_facts()` | ✅ Layer 4 | Loads parcel + child rows; extended to also load evidence |
| `RiskEngine._compute()` | ✅ Layer 4 | Pure computation; extended to attach provenance to snapshot |
| `ParcelFacts` dataclass | ✅ Layer 4 | Extended with 2 optional attrs (backward compatible) |
| `evaluate_document()` | ✅ Layer 4 | DOC-001/002/003 unchanged; DOC-004 added (the ONLY new rule) |
| `evaluate_dimension()` registry | ✅ Layer 4 | Unchanged — still 9 dimensions, same weights |
| `RiskAssessmentSnapshot` | ✅ Layer 4 | Extended with optional `evidence_provenance` field |
| `EvidenceQualityService` | ✅ Layer 5 Step 5 | Reused — no duplication |
| `EvidencePersistenceService` | ✅ Layer 5 Step 3 | Reused — no duplication |
| `POST /parcels/{id}/risk/assess` | ✅ Layer 4 | Unchanged — calls `engine.assess()` which now includes evidence |
| Alert generation | ✅ Layer 4 | Unchanged |
| AuditLog | ✅ Layer 4 | Unchanged |

**Key finding:** The RiskEngine's input boundary is `ParcelFacts` — a
dataclass populated by `_collect_facts()`. The cleanest integration is
to extend `ParcelFacts` with two optional attributes and add ONE new
rule (DOC-004) that consumes them. No existing rule was modified.

---

## 3. Evidence Input Contract

The adapter exposes ONLY evidence-supported facts — specifically,
**boolean presence flags** derived from eligible persisted evidence.

Example output:
```python
EvidenceAdapterResult(
    facts={
        "evidence_owner_name_present": True,
        "evidence_survey_number_present": True,
        "evidence_area_present": True,
        "evidence_registration_date_present": True,
        "evidence_registration_number_present": True,
        "evidence_government_id_verified": True,
    },
    provenance=[EvidenceProvenanceRecord(...)],
    total_evidence_considered=1,
    eligible_evidence_count=1,
    excluded_evidence_count=0,
)
```

**Critical design rules:**
- Facts are BOOLEAN presence flags — never raw values.
- The adapter NEVER claims "document exists → parcel is risky".
- The adapter NEVER converts low quality into high risk.
- The adapter NEVER treats absence of evidence as a negative fact.
- Only fields that the existing extractor actually produces are mapped
  to facts (no invented field names).

---

## 4. Evidence Quality Gating

| Quality status | Eligible? | Reason |
|---|---|---|
| `high` | ✅ Yes | Confidence ≥ 0.85, validation passed, all fields extracted |
| `medium` | ✅ Yes | Confidence ≥ 0.60, validation passed or incomplete |
| `low` | ❌ No | Confidence < 0.60 — too unreliable to inform risk |
| `insufficient` | ❌ No | No usable data (uncertain validation or real-unavailable) |

**Rationale (DOCUMENTED):** Evidence quality is NOT a risk score.
Excluding low-quality evidence does NOT raise risk — the RiskEngine
falls back to its existing Layer 4 behavior (the 32 original rules
already handle missing data).

Excluded evidence is recorded in provenance with the exclusion reason,
so the audit trail is complete.

---

## 5. Adapter Architecture

**File:** `backend/app/risk/evidence_adapter.py`

Pure module. No DB writes. No network. No LLM. No AI.

```
adapt_evidence(evidence_with_quality) → EvidenceAdapterResult
    │
    ├── For each (DocumentEvidence, quality) pair:
    │     ├── Quality gate (eligible?)
    │     ├── If eligible: extract safe boolean facts
    │     └── Record provenance (eligible or excluded)
    │
    └── Return facts + provenance + summary counts
```

The adapter is a PURE FUNCTION — same input → same output, always.

---

## 6. RiskEngine Integration Point

The adapter is called from `RiskEngine._collect_facts()` — the EXACT
existing input boundary. The flow:

1. `_collect_facts()` loads all parcel + child rows (unchanged).
2. **NEW:** If documents exist, `_build_evidence_facts()` is called:
   - Loads latest `DocumentEvidence` per document (one query).
   - Computes `EvidenceQualitySnapshot` per evidence (reuses Step 5 service).
   - Runs `adapt_evidence()` — pure function.
3. The result's `facts` + `provenance` are attached to `ParcelFacts`
   as optional attributes.
4. `_compute()` runs the 9 dimension evaluators (unchanged) + attaches
   provenance to the `RiskAssessmentSnapshot`.

**The existing 32 rules are UNCHANGED.** Only ONE new rule (DOC-004)
was added — it consumes `evidence_facts` and produces a small positive
signal (-5 points, severity=info) when title-deed evidence confirms
owner_name + survey_number.

---

## 7. Provenance Design

Every evidence-derived input is traceable to:
- `evidence_id` (DocumentEvidence PK)
- `document_id`
- `version` (evidence version)
- `document_type`
- `provider` (OCR provider)
- `extraction_version`
- `quality_status`
- `confidence`
- `eligible` (bool)
- `exclusion_reason` (if excluded)
- `contributed_facts` (list of safe fact keys)

Provenance is attached to `RiskAssessmentSnapshot.evidence_provenance`
and serialized into the `risk_assessments.explanation` JSON column.

**Privacy:** The provenance dict contains NO raw OCR text, NO field
values, NO Aadhaar/PAN. Only safe metadata.

---

## 8. Version Selection

The adapter uses the LATEST persisted evidence version per document,
deterministically:

```sql
SELECT * FROM document_evidence
WHERE document_id IN (?, ?, ...)
ORDER BY document_id ASC, version DESC
```

The first row per document wins (highest version). Historical evidence
is NEVER overwritten — it remains in the table for audit.

If no evidence exists for a document, the adapter contributes no
facts for that document. The RiskEngine falls back to its existing
Layer 4 behavior.

---

## 9. Determinism

The same `documents + evidence versions + quality snapshots + parcel
facts` produce the same `EvidenceAdapterResult` and therefore the same
`RiskAssessmentSnapshot`. Verified by:
- `TestDeterministicAssessment::test_same_input_same_output`
- `TestDeterministicAssessment::test_facts_order_stable`
- Live PG verification: reassessment produces identical score.

No randomness. No LLM. No external API. No probabilistic inference.

---

## 10. API Changes

**ZERO new endpoints.** The existing `POST /parcels/{id}/risk/assess`
endpoint now produces assessments that include evidence-derived
findings (DOC-004) + provenance. The response shape is unchanged —
`evidence_provenance` is an optional field that defaults to `None`
when no evidence exists.

All existing endpoints remain compatible:
- `GET /parcels/{id}/risk/latest` ✅
- `GET /risk/summary` ✅
- `GET /parcels/{id}/risk` ✅
- All alert APIs ✅
- All parcel APIs ✅
- All Layer 5 evidence APIs ✅

---

## 11. Database Changes

**MIGRATIONS: 0**

No new tables. No new columns. No new indexes.

The adapter output flows through the existing
`risk_assessments.explanation` Text column (JSON-serialized). The
`RiskAssessmentSnapshot.evidence_provenance` field is optional and
defaults to `None` — existing rows are unaffected.

---

## 12. AuditLog Behavior

The existing `POST /parcels/{id}/risk/assess` endpoint already creates
an `AuditLog` entry with safe metadata (parcel_id, overall_score,
risk_level, confidence). This is UNCHANGED.

The evidence provenance is stored in the `RiskAssessment.explanation`
JSON, NOT in `AuditLog.changes`. This avoids polluting the audit log
with large provenance payloads.

**No raw OCR, no Aadhaar/PAN, no field values** in AuditLog — verified
by source inspection + privacy tests.

---

## 13. Privacy Audit

### Source-level scan

Grepped `evidence_adapter.py`, `engine.py`, `rules.py`, `models.py`
for Aadhaar/PAN patterns. Result: only docstring references explaining
the privacy rule. No code path stores or returns raw identifiers.

### Output scan

The `EvidenceAdapterResult.to_safe_dict()` and
`RiskAssessmentSnapshot.evidence_provenance` contain only:
- Boolean presence flags (e.g. `evidence_owner_name_present: True`)
- Safe metadata (evidence_id, version, quality_status, etc.)

NO raw OCR text, NO field values, NO Aadhaar/PAN.

### Live verification

`scripts/verify_layer5_step7_postgres.py` step 6 scans the full
snapshot JSON for 4 sensitive patterns. **PASS** — no leaks.

### Government ID handling

`government_id_present` is mapped to
`evidence_government_id_verified: True` — a boolean. The raw Aadhaar/PAN
value is NEVER in the adapter output.

---

## 14. Test Results

**File:** `backend/tests/test_layer5_step7_evidence_integration.py` — **69 tests**

All test groups A–AH pass:
- A. Evidence adapter discovery ✅
- B. Latest evidence selection ✅
- C. Evidence version selection ✅
- D. Quality gating ✅
- E. High quality evidence ✅
- F. Medium quality evidence ✅
- G. Low quality evidence ✅
- H. Insufficient evidence ✅
- I. Missing evidence ✅
- J. Invalid evidence ✅
- K. Uncertain evidence ✅
- L. Unsupported document type ✅
- M. Unsupported field ✅
- N. Malformed extraction ✅
- O. Provenance preservation ✅
- P. Safe provenance ✅
- Q. Sensitive-data exclusion ✅
- R. Deterministic repeated assessment ✅
- S. RiskEngine rule preservation ✅
- T. Risk score preservation when no eligible evidence ✅
- U. Evidence-informed risk assessment ✅
- V-Z + AA-AH (snapshot, no raw OCR, no Aadhaar/PAN, multiple docs, etc.) ✅

---

## 15. Live PostgreSQL Verification

Ran `scripts/verify_layer5_step7_postgres.py`. All 16 checks PASS:

1. ✅ Existing risk assessment works (score=2 without evidence)
2. ✅ Evidence persisted (v1, id=36)
3. ✅ Quality retrieved (high)
4. ✅ Risk assessment consumes eligible evidence (DOC-004 fired)
5. ✅ RiskAssessment computation works
6. ✅ Score matches (2=2)
7. ✅ Alerts remain compatible (25→25)
8. ✅ AuditLog unchanged (36→36 — engine.assess() doesn't write)
9. ✅ Provenance preserved (6 facts + full provenance)
10. ✅ No sensitive data exposed
11. ✅ Historical evidence intact (2 versions)
12. ✅ Deterministic reassessment (same score)
13. ✅ Latest evidence version used (v2)
14. ✅ Low/insufficient doesn't become fabricated (DOC-004 is info, -5 pts)
15. ✅ No orphan records (cleanup restores baseline)
16. ✅ Existing Layer 4 behavior intact (PARC001 risk_score=15→15)

---

## 16. Layer 4 Regression

```
Backend pytest:  645 passed   (576 existing + 69 new Step 7)
mypy:            Success: no issues found in 72 source files
black:           All done — 99 files unchanged
ruff (new code): All checks passed
```

All Layer 4 tests pass unchanged. The existing 32 rules are
byte-for-byte identical — only DOC-004 was added. RiskEngine config
(9 dimensions, weights, ALERT_THRESHOLD=60) is unchanged.

---

## 17. Layer 5 Regression

```
Frontend tests:  158 passed  (no frontend changes in Step 7)
TypeScript:      clean
ESLint:          clean
Next.js build:   all 4 routes compile
```

Layer 5 Steps 1–6 behavior remains intact. The Step 6 UI continues
working unchanged (no frontend changes were made).

---

## 18. Performance Verification

- **No N+1 evidence queries:** Latest evidence is loaded via a single
  `SELECT ... WHERE document_id IN (?, ?, ...) ORDER BY document_id ASC,
  version DESC` query.
- **No duplicate evidence extraction:** The adapter is called once per
  `engine.assess()` call.
- **No duplicate RiskEngine calculation:** The engine runs once per
  `assess()` call.
- **No repeated quality calculation:** Quality is computed once per
  evidence via the existing `EvidenceQualityService`.
- **No polling:** The adapter is synchronous within the assessment flow.

---

## 19. Known Limitations

1. **Only one new rule (DOC-004).** The evidence adapter currently
   feeds only the document dimension. A future step could extend the
   adapter to feed litigation, encumbrance, mutation, compensation,
   and payment dimensions — but each would require a new rule
   (DOC-005, LIT-005, ENC-005, etc.) and careful design to avoid
   duplicating Layer 4's existing logic.

2. **DOC-004 is a small positive signal (-5 points).** It does NOT
   raise risk — it slightly lowers the document dimension score when
   title-deed evidence confirms owner_name + survey_number. This is
   intentional: evidence quality is NOT a risk score, and verified
   evidence should slightly reduce document risk, not increase it.

3. **The adapter does not cross-reference evidence with the parcel's
   existing facts.** For example, if the evidence says
   `owner_name="Aarav Sharma"` and the parcel's `owner_name` is
   "Ramesh Kumar", the adapter does NOT flag the discrepancy. A future
   step could add cross-referencing — but that would require careful
   design to avoid making legal conclusions.

4. **The adapter uses the latest evidence version only.** Historical
   evidence versions are preserved in the DB but are NOT consumed by
   the risk assessment. A future step could add a "compare versions"
   feature to detect changes over time.

5. **The `evidence_provenance` field in `RiskAssessmentSnapshot` is
   optional.** Existing API consumers that don't read it are unaffected.
   The Step 6 frontend does not yet display provenance in the risk
   panel — a future step could extend the Risk Intelligence UI.

6. **No frontend changes.** The Step 6 UI continues working unchanged.
   The new `evidence_provenance` field is available in the API response
   but is not yet rendered. A future step can extend the
   `RiskIntelligenceSection` to show "Evidence considered: N items
   (M eligible)".

---

## 20. Files Created

| Path | Purpose |
|---|---|
| `backend/app/risk/evidence_adapter.py` | The ONLY bridge between Layer 5 and Layer 4. Pure functions, quality-gated, provenance-preserving. |
| `backend/tests/test_layer5_step7_evidence_integration.py` | 69 tests covering all A–AH test groups. |
| `scripts/verify_layer5_step7_postgres.py` | Real PostgreSQL verification — 16 checks. |
| `docs/LAYER5_STEP7_EVIDENCE_RISKENGINE_INTEGRATION_IMPLEMENTATION_REPORT.md` | This report. |

---

## 21. Files Modified

| Path | Change |
|---|---|
| `backend/app/risk/rules.py` | `ParcelFacts` extended with 2 optional attrs (`evidence_facts`, `evidence_provenance`). `evaluate_document()` extended with DOC-004 (the ONLY new rule). Existing DOC-001/002/003 unchanged. |
| `backend/app/risk/engine.py` | `_collect_facts()` extended to load evidence + quality + run adapter. `_compute()` extended to attach provenance to snapshot. Existing computation unchanged. |
| `backend/app/risk/models.py` | `RiskAssessmentSnapshot` extended with optional `evidence_provenance` field (defaults to None). |

**No migrations. No new tables. No new columns. No frontend changes.
The existing 32 rules are unchanged. The RiskEngine config (9 dimensions,
weights, thresholds) is unchanged.**

---

## 22. Final PASS / BLOCKED Status

### PASS criteria — all met:

- ✅ Evidence adapter implemented (`evidence_adapter.py`)
- ✅ Evidence quality gating implemented (high + medium eligible; low + insufficient excluded)
- ✅ Latest evidence version selected deterministically (ORDER BY version DESC)
- ✅ Provenance preserved (full per-evidence provenance in snapshot)
- ✅ Sensitive data protected (boolean facts only, no raw OCR/PII)
- ✅ Existing RiskEngine remains authoritative (adapter produces facts, not scores)
- ✅ Existing Layer 4 rules remain intact (32 rules unchanged; 1 new DOC-004 added)
- ✅ Risk assessment endpoint works (`POST /parcels/{id}/risk/assess` unchanged)
- ✅ RiskAssessment persistence works (explanation JSON includes provenance)
- ✅ `parcels.risk_score` synchronization works (unchanged)
- ✅ Alert generation remains compatible (unchanged)
- ✅ AuditLog remains safe (no raw OCR / PII)
- ✅ Historical evidence preserved (2 versions in PG verification)
- ✅ Deterministic reassessment verified (same score on rerun)
- ✅ Real PostgreSQL verification passes (16/16 checks)
- ✅ Privacy audit passes (no sensitive patterns in any output)
- ✅ Full backend regression passes (645 tests)
- ✅ Frontend regression passes (158 tests, no frontend changes)
- ✅ Type checks pass (mypy clean)
- ✅ Lint passes (black + ruff clean)
- ✅ Production build passes (all 4 routes compile)
- ✅ No unnecessary migrations (MIGRATIONS: 0)
- ✅ No unrelated frontend redesign (FRONTEND CHANGES: NO)
- ✅ No raw OCR/sensitive data leaks (privacy scan PASS)

### IMPLEMENTATION: ✅ PASS

---

**STOPPING HERE. DO NOT START LAYER 5 STEP 8.**
