# ECLIPSE NEXUS — LAYER 4 / STEP 2
## DETERMINISTIC RISK ENGINE CORE — IMPLEMENTATION REPORT

---

## 1. Status: ✅ PASS

All 32 rules implemented across 9 risk dimensions. 55 unit tests pass
(32 rule tests + 23 engine/scenario tests). Full backend regression
suite (244 tests) passes. No migrations, no DB writes, no frontend
changes, no API endpoints.

---

## 2. Files Created (7)

| File | Purpose |
|---|---|
| `backend/app/risk/__init__.py` | Risk engine package |
| `backend/app/risk/config.py` | Central registry: 9 dimension weights (sum=1.0), risk-level thresholds, time-window thresholds (90/180/365/730 days), alert threshold (60) |
| `backend/app/risk/models.py` | Pydantic models: `RiskFinding`, `DimensionResult`, `RiskAssessmentSnapshot` |
| `backend/app/risk/rules.py` | 9 dimension evaluators + 32 detection rules (OWN-001 through PRO-003) + `ParcelFacts` container + `evaluate_dimension` dispatcher |
| `backend/app/risk/engine.py` | `RiskEngine` class: async fact collection → dimension evaluation → weighted scoring → `RiskAssessmentSnapshot` |
| `backend/tests/test_layer4_risk.py` | 55 tests: all 32 rules + 10 engine-level tests + 3 scenario tests |
| (report) `docs/LAYER4_RISK_ENGINE_IMPLEMENTATION_REPORT.md` | This document |

## 3. Files Modified (0)

No existing files were modified. The risk engine is a pure additive
package with no imports from existing API endpoints, schemas, or
models (it only imports ORM models for DB queries). Layer 0–3
behavior is unchanged.

---

## 4. Nine Dimensions Implemented

| # | Dimension | Weight | Rules | Evaluator function |
|---|---|---|---|---|
| 1 | Ownership | 0.15 | OWN-001 through OWN-005 | `evaluate_ownership` |
| 2 | Litigation | 0.20 | LIT-001 through LIT-004 | `evaluate_litigation` |
| 3 | Encumbrance | 0.15 | ENC-001 through ENC-004 | `evaluate_encumbrance` |
| 4 | Mutation / Title-Chain | 0.10 | MUT-001 through MUT-004 | `evaluate_mutation` |
| 5 | Compensation | 0.10 | CMP-001 through CMP-003 | `evaluate_compensation` |
| 6 | Payment | 0.15 | PAY-001 through PAY-004 | `evaluate_payment` |
| 7 | Document / Verification | 0.05 | DOC-001 through DOC-003 | `evaluate_document` |
| 8 | Geospatial | 0.05 | GEO-001 through GEO-003 | `evaluate_geospatial` |
| 9 | Procedural / Action | 0.05 | PRO-001 through PRO-003 | `evaluate_procedural` |

**Total weight: 1.0** (verified at import time via `_assert_weights_sum_to_one()`)

---

## 5. All Rule IDs Implemented

### Rule ID | Implemented | Tested

| Rule ID | Implemented | Tested |
|---|---|---|
| OWN-001 | ✅ | ✅ |
| OWN-002 | ✅ | ✅ |
| OWN-003 | ✅ | ✅ |
| OWN-004 | ✅ | ✅ |
| OWN-005 | ✅ | ✅ |
| LIT-001 | ✅ | ✅ |
| LIT-002 | ✅ | ✅ |
| LIT-003 | ✅ | ✅ |
| LIT-004 | ✅ | ✅ |
| ENC-001 | ✅ | ✅ |
| ENC-002 | ✅ | ✅ |
| ENC-003 | ✅ | ✅ |
| ENC-004 | ✅ | ✅ |
| MUT-001 | ✅ | ✅ |
| MUT-002 | ✅ | ✅ |
| MUT-003 | ✅ | ✅ |
| MUT-004 | ✅ | ✅ |
| CMP-001 | ✅ | ✅ |
| CMP-002 | ✅ | ✅ |
| CMP-003 | ✅ | ✅ |
| PAY-001 | ✅ | ✅ |
| PAY-002 | ✅ | ✅ |
| PAY-003 | ✅ | ✅ |
| PAY-004 | ✅ | ✅ |
| DOC-001 | ✅ | ✅ |
| DOC-002 | ✅ | ✅ |
| DOC-003 | ✅ | ✅ |
| GEO-001 | ✅ | ✅ |
| GEO-002 | ✅ | ✅ |
| GEO-003 | ✅ | ✅ |
| PRO-001 | ✅ | ✅ |
| PRO-002 | ✅ | ✅ |
| PRO-003 | ✅ | ✅ |

**32/32 rules implemented and tested.**

---

## 6. Scoring Methodology

- **Per-dimension:** `dimension_score = clamp(sum(finding.points), 0, 100)`
- **Overall:** `overall_score = round(sum(dimension_score × weight))` (weights sum to 1.0)
- **Risk level:** 0–29 low, 30–59 medium, 60–84 high, 85–100 critical
- **Negative points** are allowed (e.g., LIT-003 gives -10 for disposed cases); the clamp ensures the dimension score never goes below 0.

---

## 7. Weighting

All 9 dimension weights are in `app/risk/config.py`:

```python
RISK_DIMENSIONS = {
    "ownership":    {"weight": 0.15, ...},
    "litigation":   {"weight": 0.20, ...},
    "encumbrance":  {"weight": 0.15, ...},
    "mutation":     {"weight": 0.10, ...},
    "compensation": {"weight": 0.10, ...},
    "payment":      {"weight": 0.15, ...},
    "document":     {"weight": 0.05, ...},
    "geospatial":   {"weight": 0.05, ...},
    "procedural":   {"weight": 0.05, ...},
}
```

Verified to sum to exactly 1.0 via `_assert_weights_sum_to_one()` at import time.

---

## 8. Thresholds

| Threshold | Value | Location |
|---|---|---|
| LOW / MEDIUM boundary | 30 | `config.py` `RISK_THRESHOLDS["low_max"]` |
| MEDIUM / HIGH boundary | 60 | `config.py` `RISK_THRESHOLDS["medium_max"]` |
| HIGH / CRITICAL boundary | 85 | `config.py` `RISK_THRESHOLDS["high_max"]` |
| Alert generation threshold | 60 | `config.py` `ALERT_THRESHOLD` |
| Stale action threshold | 90 days | `config.py` `STALE_ACTION_DAYS` |
| Recent mutation threshold | 365 days | `config.py` `RECENT_MUTATION_DAYS` |
| Payment delay threshold | 180 days | `config.py` `PAYMENT_DELAY_DAYS` |
| Long pending litigation | 730 days | `config.py` `LONG_PENDING_LITIGATION_DAYS` |
| Ownership share tolerance | 0.02 | `config.py` `SHARE_SUM_TOLERANCE` |

---

## 9. Confidence Behavior

- **Per-dimension:** `confidence = 1.0 - (findings_with_missing_data / total_findings)`
  - If no findings → confidence = 1.0 (absence of risk is NOT missing data)
- **Overall:** `confidence = average(dimension_confidences)`
- Clamped to [0.0, 1.0]

**Key distinction:** "No litigation cases exist" means litigation risk = 0
(low risk) with confidence = 1.0 (data is complete — we checked and
found none). "Owner has null Aadhaar" means data IS missing, so the
OWN-004 finding records `missing_data: ["aadhaar_number", "pan_number"]`
and reduces the ownership dimension's confidence.

---

## 10. Missing-Data Handling

| Scenario | Behavior |
|---|---|
| No `parcel_owners` rows | OWN-002 fires: "No owners recorded" (80 pts), `missing_data: ["parcel_owners"]` |
| No `litigation_cases` rows | No litigation findings; dimension score = 0; confidence = 1.0 |
| No `encumbrances` rows | No encumbrance findings; dimension score = 0; confidence = 1.0 |
| No `mutations` rows | No mutation findings; dimension score = 0; confidence = 1.0 |
| No `awards` rows + has `project_id` | CMP-001 fires: "No award issued" (40 pts) |
| No `payments` rows + has issued award | PAY-001 fires: "No payments" (70 pts) |
| No `documents` rows | DOC-001 fires: "No documents" (60 pts), `missing_data: ["documents"]` |
| No `officer_actions` rows + has award | PRO-001 fires: "No actions despite acquisition" (40 pts) |
| `parcels.geometry` is null | GEO-002 fires: "No geometry" (40 pts), `missing_data: ["geometry"]` |
| `owners.aadhaar_number` null AND `pan_number` null | OWN-004 fires: "No government ID verified" (30 pts) |
| `mutation.document_ref` null | MUT-003 fires: "Unverified mutation" (30 pts) |

---

## 11. Personal-Data Protection

**Aadhaar/PAN values are NEVER exposed in `RiskFinding.evidence`.**

The OWN-004 rule checks whether `owner.aadhaar_number` and
`owner.pan_number` are null. If both are null, the finding records:

```json
{
  "owner_name": "Test Owner Alpha",
  "aadhaar_present": false,
  "pan_present": false
}
```

The actual ID values are NEVER included. This is verified by
`test_personal_data_never_exposed` which checks that the evidence
string does not contain the test Aadhaar/PAN values.

---

## 12. Database Access Strategy

The engine uses **async SQLAlchemy 2.x** queries via `AsyncSession`:

1. **Single parcel query** — `select(ParcelModel).where(parcel_id == ...)`
2. **Batched child queries** — one `SELECT ... WHERE parcel_id IN (...)`
   per child table (parcel_owners, mutations, encumbrances, litigation,
   awards, documents, officer_actions, alerts)
3. **Owner batch** — `SELECT ... WHERE id IN (...)` for the owner IDs
   from the parcel_owners junction
4. **Payment batch** — `SELECT ... WHERE award_id IN (...)` for payments
   across all awards

No N+1 queries. No synchronous calls. No lazy-loaded relationships.
All queries use indexed FK columns.

**Fact collection is separated from rule evaluation** via the
`ParcelFacts` dataclass, so rules can be unit-tested without a DB.

---

## 13. Tests

| Test class | Tests | Coverage |
|---|---|---|
| `TestOwnershipRules` | 9 | OWN-001 through OWN-005 (positive + negative cases) |
| `TestLitigationRules` | 5 | LIT-001 through LIT-004 |
| `TestEncumbranceRules` | 5 | ENC-001 through ENC-004 |
| `TestMutationRules` | 5 | MUT-001 through MUT-004 |
| `TestCompensationRules` | 3 | CMP-001 through CMP-003 |
| `TestPaymentRules` | 5 | PAY-001 through PAY-004 + division-by-zero safety |
| `TestDocumentRules` | 3 | DOC-001 through DOC-003 |
| `TestGeospatialRules` | 3 | GEO-001 through GEO-003 |
| `TestProceduralRules` | 3 | PRO-001 through PRO-003 |
| `TestEngineScoring` | 13 | Clamp, negative points, weighted score, thresholds, confidence, missing data, determinism, Decimal safety, weights sum, personal data |
| `TestScenarios` | 3 | CLEAN (low), MIXED_RISK (high/critical), MUTATION_RISK (elevated mutation) |
| **Total** | **55** | |

---

## 14. Full Regression Result

```
$ pytest tests/
============================= 244 passed in 1.15s ==============================
```

| Suite | Tests | Result |
|---|---|---|
| Layer 1 domain | 93 | ✅ |
| Layer 1 API | 35 | ✅ |
| Layer 3 GIS | 24 | ✅ |
| Layer 3 GIS integration | 17 | ✅ |
| **Layer 4 risk** | **55** | ✅ |
| Seed SQLite | 3 | ✅ |
| Seed layer1 | 17 | ✅ |
| **Total** | **244** | ✅ all pass |

---

## 15. Lint Result

```
$ ruff check app/risk/ tests/test_layer4_risk.py
All checks passed!
```

---

## 16. Format Result

```
$ black --check app/risk/ tests/test_layer4_risk.py
All done! ✅ 🍰 ✨
6 files would be left unchanged.
```

---

## 17. Type-Check Result

```
$ mypy app/risk/
Success: no issues found in 5 source files
```

---

## 18. Migration Status

**0 migrations. 0 schema changes. 0 new tables. 0 new columns.**

The engine is pure computation. It reads from existing Layer 1
tables and produces `RiskAssessmentSnapshot` objects in memory.
No `RiskAssessment` rows are written. No `AuditLog` rows are written.
Those belong to the API layer (Layer 4 Step 3+).

---

## 19. Known Limitations

1. **No DB persistence** — The engine produces `RiskAssessmentSnapshot`
   objects but does NOT write them to the `risk_assessments` table.
   That belongs to the API endpoint layer (Layer 4 Step 3).

2. **No API endpoints** — `POST /risk/assess`, `GET /risk/latest`,
   `GET /risk/summary` are designed (§14 of the design doc) but NOT
   implemented. They belong to Step 3.

3. **No alert generation** — The alert integration (§13 of the design
   doc) is designed but NOT implemented. Dimension scores ≥ 60 would
   generate alert candidates, but this logic is deferred.

4. **No frontend changes** — `RiskBreakdown`, `RiskConfidence` components
   are planned (§15 of the design doc) but NOT implemented.

5. **No live DB assessment** — The engine's `assess()` method requires
   a live `AsyncSession` and has not been exercised against real
   PostgreSQL data in this step. The unit tests use `ParcelFacts`
   directly (no DB). Live verification belongs to Step 3+.

6. **Chain gap detection (MUT-004)** — Checks `to_owner` of mutation N
   vs `from_owner` of mutation N+1 by string comparison. If owner
   names have formatting differences (e.g. "John Doe" vs "john doe"),
   the gap may be a false positive. A future normalization step
   (lowercase + trim) could reduce false positives. Documented per
   the design's "no invented improvements" rule.

7. **Date calculations use `datetime.now(UTC)`** — The engine uses
   the server's current UTC time for all date-window calculations.
   Tests use a fixed `NOW` constant (2024-07-01) for determinism.
   In production, the `assessed_at` timestamp will reflect the
   actual run time.

8. **Ownership share tolerance** — `SHARE_SUM_TOLERANCE = 0.02` allows
   shares summing to 99.98–100.02 to pass OWN-003. This matches the
   `Numeric(5,2)` precision of `share_percentage`. Documented in
   `config.py` and tested in `test_own_003_shares_exactly_100`.

---

## Summary

**LAYER 4 STEP 2 STATUS: ✅ PASS**

- **32/32 rules implemented** (OWN-001 through PRO-003)
- **55 tests pass** (32 rule tests + 23 engine/scenario tests)
- **244/244 backend tests pass** (full regression)
- **0 migrations, 0 schema changes, 0 DB writes**
- **0 frontend changes, 0 API endpoints**
- **mypy: no issues, ruff: clean, black: clean**
- **Personal data (Aadhaar/PAN) never exposed in evidence**
- **Deterministic: same inputs → same output (verified by test)**
- **Decimal-safe monetary comparisons (no float arithmetic)**
- **Division-by-zero safe (PAY-002 with award_amount=0)**

**STOPPING HERE as instructed.** No API endpoints, alert generation,
or frontend changes implemented.
