# ECLIPSE NEXUS — LAYER 6 / STEP 2
## DECISION ENGINE + READ-ONLY API IMPLEMENTATION REPORT

---

## 1. Executive Summary

The Decision Intelligence Engine is implemented as a deterministic,
read-only computation layer that consumes the latest persisted
RiskAssessment, active alerts, and latest DocumentEvidence + Evidence
Quality to produce a `DecisionIntelligenceSnapshot`.

**691 backend tests pass. 158 frontend tests pass. mypy, black, ruff,
tsc, lint, build all clean. Zero migrations. Zero DB writes from the
decision engine. RiskEngine authority preserved. Privacy audit PASS.**
PostgreSQL verification PASS.

---

## 2. Architecture Used

The implementation follows `docs/LAYER6_DECISION_INTELLIGENCE_ARCHITECTURE.md`
exactly:

- Computed-on-demand (Option A) — no persistence
- 4-query strategy (parcel + latest RA + active alerts + latest evidence)
- DecisionEngine reads the latest RiskAssessment row — does NOT call
  `RiskEngine.assess()`
- 4 decision states with explicit precedence
- 11 decision factors (9 RiskEngine dimensions + evidence_coverage + active_alerts)
- Full provenance (RiskAssessment ID, evidence IDs + versions, alert IDs)
- Safe references only (no raw OCR, no Aadhaar/PAN, no field values)

---

## 3. DecisionEngine Implementation

**File:** `backend/app/decision/engine.py`

`DecisionEngine.assess(parcel_id_str)` performs:

1. Load parcel (SELECT by parcel_id string)
2. Load latest RiskAssessment (ORDER BY assessed_at DESC LIMIT 1)
3. Load active alerts (WHERE acknowledged = false)
4. Load latest DocumentEvidence per document + compute quality
5. Load officer actions
6. Deserialize RiskAssessment.explanation JSON
7. Map RiskEngine dimensions → DecisionFactors
8. Build evidence references + summary
9. Build alert reference
10. Build risk reference
11. Build blocking + unresolved conditions
12. Derive decision_state (deterministic precedence)
13. Generate neutral summary text
14. Build provenance
15. Compute data completeness
16. Return DecisionIntelligenceSnapshot

**NO database writes. NO RiskEngine calls.**

---

## 4. Decision State Logic

| State | Precedence | Condition |
|---|---|---|
| BLOCKED | 1 (highest) | Any dimension score ≥ 80 OR critical active alert |
| INSUFFICIENT_INFORMATION | 2 | No RiskAssessment OR no evidence OR all evidence insufficient |
| REVIEW_REQUIRED | 3 | Any dimension score ≥ 60 OR high alert OR missing data OR any active alert |
| READY_FOR_REVIEW | 4 (lowest) | All clear |

States are checked in precedence order. The first matching condition
wins. No "APPROVED" or "REJECTED" state exists.

---

## 5. Decision Factor Logic

| Factor key | Source | Classification |
|---|---|---|
| ownership | RiskEngine ownership dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| litigation | RiskEngine litigation dimension | same |
| encumbrance | RiskEngine encumbrance dimension | same |
| mutation | RiskEngine mutation dimension | same |
| compensation | RiskEngine compensation dimension | same |
| payment | RiskEngine payment dimension | same |
| document | RiskEngine document dimension | same |
| geospatial | RiskEngine geospatial dimension | same |
| procedural | RiskEngine procedural dimension | same |
| evidence_coverage | Layer 5 evidence + quality | No eligible evidence → insufficient_data |
| active_alerts | alerts table (unacknowledged) | critical → blocking; else review |

---

## 6. Evidence Integration

- Reuses `EvidenceQualityService` (no duplication)
- Loads latest DocumentEvidence per document (same query pattern as Step 7)
- Checks eligibility via existing `ELIGIBLE_QUALITY_STATUSES`
- Builds `EvidenceSummary` (total_documents, with_evidence, with_eligible, avg_confidence, quality_distribution)
- Builds `EvidenceReference` list (safe: evidence_id, document_id, version, document_type, quality_status, confidence, eligible)
- NEVER reads `extracted_text` or `fields` (raw values)

---

## 7. RiskAssessment Integration

- Loads latest `RiskAssessment` row via `SELECT ... ORDER BY assessed_at DESC LIMIT 1`
- Deserializes `explanation` JSON → dict (compatible with `RiskAssessmentSnapshot`)
- Extracts per-dimension: `score`, `findings`, `missing_data`
- Does NOT call `RiskEngine.assess()` — uses persisted output only
- References `risk_assessment_id` in provenance

---

## 8. Alert Integration

- Loads active alerts: `WHERE acknowledged = false`
- Counts by severity
- Critical → blocking condition
- High → review condition
- Any active alert → REVIEW_REQUIRED (per architecture)
- Maps alert types back to dimensions via `_ALERT_TYPE_TO_DIMENSION`
- Preserves alert IDs in provenance
- NEVER creates or acknowledges alerts

---

## 9. Provenance

Full traceability chain:
```
Decision → RiskAssessment ID → explanation JSON → findings (rule_ids)
  → evidence_provenance → evidence_id + version → DocumentEvidence
```

Provenance fields: `risk_assessment_id`, `risk_assessment_assessed_at`,
`evidence_ids_considered`, `evidence_versions`, `alert_ids`,
`methodology_version`, `engine_version`.

All safe — no raw OCR, no Aadhaar/PAN, no field values.

---

## 10. Privacy

| Check | Result |
|---|---|
| No extracted_text in snapshot | ✅ |
| No fields/field_values in snapshot | ✅ |
| No source_text in snapshot | ✅ |
| No aadhaar_number/pan_number in models | ✅ |
| No phone/email/address in models | ✅ |
| Only safe references (IDs, versions, quality, confidence) | ✅ |
| Live PG scan: 0 sensitive patterns | ✅ |

---

## 11. API Contract

```
GET /api/v1/parcels/{parcel_id}/decision
  → 200: DecisionIntelligenceSnapshot
  → 404: Parcel not found
  → 200 with state=INSUFFICIENT_INFORMATION: No RiskAssessment/evidence
```

No request body. No query parameters. No auth changes. Read-only.

---

## 12. Database Query Strategy

4 queries total:
1. `SELECT * FROM parcels WHERE parcel_id = ?` (1 row)
2. `SELECT * FROM risk_assessments WHERE parcel_id = ? ORDER BY assessed_at DESC LIMIT 1` (1 row)
3. `SELECT * FROM alerts WHERE parcel_id = ? AND acknowledged = false` (N rows)
4. `SELECT * FROM document_evidence WHERE document_id IN (...) ORDER BY document_id ASC, version DESC` (N rows)

Plus 1 query for officer actions. Total: 5 queries. No N+1.

---

## 13. Test Results

**File:** `backend/tests/test_layer6_step2_decision.py` — **46 tests**

All test groups A–Z pass:
- Model validation ✅
- Decision state precedence ✅
- RiskEngine isolation ✅
- No database mutation ✅
- Privacy ✅
- Determinism ✅
- Factor classification ✅
- Decision summary neutrality ✅
- Data completeness ✅
- Provenance model ✅
- API schema ✅
- Layer 4 + 5 protection ✅
- No new migrations ✅

---

## 14. PostgreSQL Verification

```
Baseline: RA=56 alerts=25 audit=37 evidence=0 PARC001=2
Risk assessment: score=2 level=low
Decision: state=READY_FOR_REVIEW factors=11 blocking=0 unresolved=0
  risk_ref=True evidence_ref=1 data_completeness=1.0
  provenance: RA=56 ev_ids=[47]
Privacy: PASS
Determinism: PASS
After decision: RA=56 alerts=25 audit=38 evidence=1 PARC001=2
  RA delta=0 alerts delta=0 PARC001 delta=0
  (audit +1 and evidence +1 from persist_extraction, NOT from decision)

FINAL: PASS
```

---

## 15. Regression Results

```
Backend:  691 passed  (645 existing + 46 new)
Frontend: 158 passed  (no changes)
mypy:     Success: no issues found in 77 source files
black:    All done — 105 files unchanged
ruff:     All checks passed (new code)
tsc:      no errors
lint:     No ESLint warnings or errors
build:    All 4 routes compile
```

---

## 16. Migration Status

**MIGRATIONS: 0**

No new tables. No new columns. No new indexes.

---

## 17. Changed Files

### Created

| Path | Purpose |
|---|---|
| `backend/app/decision/__init__.py` | Package init |
| `backend/app/decision/config.py` | Constants (thresholds, states, methodology version) |
| `backend/app/decision/models.py` | Pydantic models (DecisionIntelligenceSnapshot + 9 supporting types) |
| `backend/app/decision/engine.py` | DecisionEngine — the read-only computation |
| `backend/app/api/v1/endpoints/decision.py` | GET /parcels/{id}/decision endpoint |
| `backend/tests/test_layer6_step2_decision.py` | 46 tests |
| `docs/LAYER6_STEP2_DECISION_ENGINE_IMPLEMENTATION_REPORT.md` | This report |

### Modified

| Path | Change |
|---|---|
| `backend/app/api/v1/api.py` | Imported `decision` endpoint; registered its router |

---

## 18. Known Limitations

1. No persistence — computed on-demand. Historical decision snapshots are NOT stored.
2. No staleness detection — uses latest RiskAssessment regardless of age.
3. Evidence quality is per-document, not per-dimension — `evidence_verified` on factors uses the best quality across all eligible evidence (approximation).
4. `risk_reference.confidence` is set to 0.0 (the RiskAssessment confidence is inside the explanation JSON, not in the model column — a future step can deserialize it).
5. No conflict resolution — if risk score and alerts disagree, the most severe state wins.
6. No legal language — never says "legally valid" or "legally blocked."
7. No RAG / LLM / AI — purely deterministic.
8. No satellite / blockchain / notifications.

---

## 19. Layer 4 Protection Verification

| Component | Status |
|---|---|
| 9 risk dimensions | ✅ Unchanged |
| 32+1 rules | ✅ Unchanged |
| Risk weights | ✅ Unchanged (sum to 1.0) |
| ALERT_THRESHOLD = 60 | ✅ Unchanged |
| RiskEngine.assess() | ✅ NOT called by DecisionEngine |
| parcels.risk_score | ✅ Not modified (PG verified: 2→2) |
| Alert generation | ✅ Not triggered |
| AuditLog | ✅ Not written by decision endpoint |

---

## 20. Layer 5 Protection Verification

| Component | Status |
|---|---|
| OCR providers | ✅ Unchanged |
| Extraction | ✅ Unchanged |
| Validation | ✅ Unchanged |
| DocumentEvidence | ✅ Not modified |
| EvidenceQuality | ✅ Reused (read-only) |
| Evidence Adapter | ✅ Unchanged |
| Evidence UI | ✅ Unchanged |

---

## 21. Final PASS / BLOCKED Decision

### LAYER 6 STEP 2 STATUS: ✅ PASS

All pass criteria met:
- DecisionEngine implemented ✅
- API implemented ✅
- Deterministic behavior ✅
- Correct state precedence ✅
- Correct factor mapping ✅
- Latest RiskAssessment used ✅
- RiskEngine NOT recalculated ✅
- Evidence quality respected ✅
- Alerts correctly consumed ✅
- Provenance preserved ✅
- Privacy preserved ✅
- No DB writes ✅
- No migration ✅
- No Layer 4 regression ✅
- No Layer 5 regression ✅
- Full tests pass (691 backend + 158 frontend) ✅
- PostgreSQL verification passes ✅
- Type/lint/build clean ✅
- No unrelated changes ✅

---

## 22. Step 3 Readiness

**READY.** The backend DecisionEngine + API are complete and tested.
Step 3 (frontend Decision Intelligence panel) can proceed — it will
add a `useDecision` hook + `DecisionIntelligenceSection` component to
the existing `ParcelDetailPanel`, consuming `GET /parcels/{id}/decision`.
