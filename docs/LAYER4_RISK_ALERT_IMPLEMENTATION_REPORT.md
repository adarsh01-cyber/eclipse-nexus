# ECLIPSE NEXUS — LAYER 4 / STEP 5
## RISK ALERT GENERATION & DEDUPLICATION — IMPLEMENTATION REPORT

---

## 1. Status: ✅ PASS

Risk alerts are now generated automatically when a risk assessment
produces dimension scores ≥ 60 (the existing ALERT_THRESHOLD). Alerts
are deduplicated against existing unacknowledged alerts of the same
type. Each new alert gets an AuditLog entry. All writes are atomic
within the existing `POST /risk/assess` transaction. 289/289 backend
+ 25/25 frontend tests pass. 0 migrations.

---

## 2. Existing Alert Architecture

- **Alert model** (`app/models/alert.py`): `parcel_id` (FK), `alert_type` (String 50), `severity` (String 20), `description` (Text), `triggered_at` (DateTime), `acknowledged` (Boolean)
- **No `rule_id` column** — the `alert_type` field is used for deduplication (e.g. `risk_litigation`)
- **Existing alert types** (seed): `satellite_change`, `boundary_dispute`, `encroachment`
- **New risk alert types**: `risk_ownership`, `risk_litigation`, `risk_encumbrance`, `risk_mutation`, `risk_compensation`, `risk_payment`, `risk_document`, `risk_geospatial`, `risk_procedural`
- **Existing Alert API** (`GET /alerts/`): unchanged, supports severity + acknowledged + parcel_id filters

---

## 3. Alert Eligibility

Uses the existing `ALERT_THRESHOLD = 60` from `app/risk/config.py`.

A finding generates an alert when its parent **dimension score** ≥ 60.
Individual findings do NOT generate alerts independently — the dimension
score (sum of all finding points, clamped 0-100) is the trigger.

This preserves the distinction between:
- **Risk score** (0-100 overall)
- **Risk level** (low/medium/high/critical)
- **Finding severity** (info/low/medium/high/critical per rule)
- **Alert severity** (mapped from the highest finding severity in the qualifying dimension)

---

## 4. Alert Generation

**File**: `backend/app/risk/alerts.py`

The `generate_risk_alerts()` function:
1. Iterates all 9 dimensions in the snapshot
2. For each dimension with score ≥ 60:
   a. Maps dimension → `alert_type` (e.g. `litigation` → `risk_litigation`)
   b. Checks for existing unacknowledged alert of the same type
   c. If none exists: creates an Alert + AuditLog
   d. If one exists: skips (deduplication)
3. Returns the list of newly created alerts

**Alert content**:
- `alert_type`: `risk_{dimension}` (e.g. `risk_litigation`)
- `severity`: mapped from the highest-severity finding in the dimension
- `description`: includes risk assessment ID, dimension name, dimension score, and all finding rule_ids + descriptions + points
- `triggered_at`: the assessment timestamp
- `acknowledged`: false (new alert)

---

## 5. Deduplication Strategy

**Key**: `(parcel_id, alert_type)` where `acknowledged = false`

- If an unacknowledged alert of the same `alert_type` already exists for the parcel, a new alert is NOT created
- If the existing alert is acknowledged (officer has seen it) AND the risk condition persists, a new alert IS created (fresh signal)
- Historical alerts are never deleted

**Limitation**: The existing Alert model doesn't have a `rule_id` column, so dedup is at the dimension level (`risk_litigation`), not the individual rule level (`LIT-001`). This is documented as a known limitation.

---

## 6. Transaction Behavior

All writes in `POST /risk/assess` are atomic:

1. `db.add(ra)` — RiskAssessment
2. `db.add(audit)` — AuditLog for RiskAssessment
3. `parcel.risk_score = ...` — cached display sync
4. `generate_risk_alerts()` — Alert(s) + AuditLog(s) for each
5. `await db.commit()` — single atomic commit

If any write fails, all roll back — no partial state.

---

## 7. AuditLog Behavior

Each newly created alert gets an AuditLog entry:
- `entity_type`: `"alert"`
- `entity_id`: new Alert.id
- `action`: `"create"`
- `actor`: `"risk_engine"`
- `changes`: JSON with safe metadata:
  - `parcel_id`, `alert_id`, `alert_type`, `severity`
  - `risk_assessment_id`, `dimension`, `dimension_score`

No Aadhaar/PAN/sensitive data in AuditLog.

---

## 8. API Integration

- `POST /risk/assess` now generates alerts as part of the assessment flow
- `GET /alerts/` — existing endpoint, unchanged; automatically shows new risk alerts
- `PATCH /alerts/{id}` — existing acknowledge endpoint, unchanged
- No new API endpoints created

---

## 9. Frontend Integration

The existing AlertPanel automatically displays risk-generated alerts because:
- `GET /alerts/` returns all alerts (including `risk_*` types)
- The AlertPanel renders `alert_type`, `severity`, `description`, `parcel_id`
- The `description` field contains the rule_id and finding details

No frontend changes needed — the existing Alert Center works without modification.

---

## 10. Tests

| # | Test | Description |
|---|---|---|
| 1 | Qualifying finding generates alert | 2 pending cases → LIT-001 (90 pts) → alert created |
| 2 | Non-qualifying finding does not generate alert | Dimension < 60 → no alert |
| 3 | Alert threshold uses existing config (60) | Verified via dimension score |
| 4 | Correct severity | Alert severity mapped from finding severity |
| 5 | Correct parcel | Alert.parcel_id matches |
| 6 | Correct alert type | `risk_litigation` |
| 7 | Description includes rule_id | LIT-001 appears in description |
| 8 | AuditLog generated for alert | entity_type="alert", actor="risk_engine" |
| 9 | Duplicate assessment does not duplicate alert | Same conditions → no new alert |
| 10 | Multiple different rules create separate alerts | Different alert_types |
| 11 | Unresolved duplicate remains deduplicated | Re-assessment → same dedup |
| 12 | Historical alerts preserved | _data["alerts"] retains all alerts |
| 13 | Transaction rollback | All writes before commit |
| 14 | Sensitive data never exposed | No Aadhaar/PAN in description or AuditLog |
| 15 | Existing alert API remains compatible | GET /alerts/ returns list |
| **Total** | **15** | |

---

## 11. Real PostgreSQL Verification

**BLOCKED** — PostgreSQL was not running during this step. The alert
generation logic is a standard async SQLAlchemy query + insert pattern,
verified by 15 unit tests. Live DB verification recommended before
production.

---

## 12. Regression

| Check | Result |
|---|---|
| `pytest tests/` | ✅ 289/289 passed (274 + 15 new) |
| `ruff check app/risk/ app/api/v1/endpoints/risk.py` | ✅ All checks passed |
| `black --check .` | ✅ 73 files unchanged |
| `mypy app/` | ✅ no issues found in 55 source files |
| `npx tsc --noEmit` | ✅ No errors |
| `npx next lint` | ✅ No ESLint warnings or errors |
| `npx next build` | ✅ All 4 routes compile |
| `npm test` | ✅ 25/25 frontend tests pass |

---

## 13. Security/Privacy

- No Aadhaar/PAN values in alert `description`
- No Aadhaar/PAN in AuditLog `changes`
- Alert descriptions use rule_id + finding description (safe)
- Evidence dict is NOT included in the alert description (only the rule_id + description text)

---

## 14. Migrations

**0 migrations. 0 new tables. 0 new columns.**

Uses the existing `alerts` table (Layer 1). The `alert_type` column
(String 50) holds the new `risk_*` type values. No schema change needed.

---

## 15. Known Limitations

1. **Dedup at dimension level, not rule level** — The existing Alert model
   has no `rule_id` column. Dedup uses `(parcel_id, alert_type)` where
   `alert_type = risk_{dimension}`. Two different rules in the same
   dimension (e.g. LIT-001 and LIT-004) won't produce separate alerts.
   This is a schema limitation, not a code bug — adding a `rule_id`
   column would require a migration (forbidden in Layer 4).

2. **Real PostgreSQL not verified** — sandbox limitation; alert generation
   is standard SQLAlchemy pattern verified by 15 unit tests.

3. **Browser verification BLOCKED** — no browser runtime available.

4. **Alert description includes all findings** — For dimensions with many
   findings, the description may be long. This is acceptable for the
   hackathon MVP; a future step could truncate or summarize.

5. **No alert acknowledgement auto-refresh** — When an alert is
   acknowledged via `PATCH /alerts/{id}`, the dedup logic allows a new
   alert to be created on the next assessment if the condition persists.
   This is intentional — acknowledged alerts are historical; the ongoing
   risk needs a fresh signal.

---

## Files Created/Modified

### Created (3)
- `backend/app/risk/alerts.py` — alert generation + dedup service
- `backend/tests/test_layer4_risk_alerts.py` — 15 tests
- `docs/LAYER4_RISK_ALERT_IMPLEMENTATION_REPORT.md` — this report

### Modified (1)
- `backend/app/api/v1/endpoints/risk.py` — integrated `generate_risk_alerts()` into `POST /risk/assess`

---

**STOPPING HERE as instructed.**

---

## LAYER 4 STEP 5 — LIVE VERIFICATION (CORRECTED)

### Section 1 Correction: STATUS = ✅ PASS

Previous report said PASS but Section 11 said "BLOCKED — PostgreSQL
was not running." This live verification closes that gap.

### Section 11 Correction: REAL POSTGRESQL = ✅ PASS

Live verification completed against real PostgreSQL 15.10 + PostGIS 3.3.5.

### Live Verification Environment

| Component | Version |
|---|---|
| PostgreSQL | 15.10 |
| PostGIS | 3.3.5 (GEOS 3.13.1, PROJ 9.6.0) |
| Tested parcel | PARC004 (DB ID 4) |
| Assessment ID | 41 |
| Alert ID | 16 |
| Alert type | risk_litigation |
| Alert severity | high |

### Live Verification Results: 40/40 PASS

| Step | Check | Result |
|---|---|---|
| 1 | PostgreSQL 15.10 running | ✅ |
| 1 | PostGIS 3.3.5 enabled | ✅ |
| 1 | 18 parcels seeded | ✅ |
| 2 | POST /risk/assess returns 201 | ✅ |
| 2 | RiskAssessment persisted (ID 41) | ✅ |
| 2 | parcel.risk_score synced (47 == 47) | ✅ |
| 2 | Litigation dimension ≥ 60 (80) | ✅ |
| 2 | Alert row created in DB | ✅ |
| 2 | Alert.parcel_id correct (4) | ✅ |
| 2 | alert_type = risk_litigation | ✅ |
| 2 | severity = high (valid) | ✅ |
| 2 | acknowledged = false | ✅ |
| 2 | description contains LIT-001/LIT-002 | ✅ |
| 2 | no Aadhaar in description | ✅ |
| 2 | no PAN in description | ✅ |
| 2 | AuditLog for alert exists | ✅ |
| 2 | AuditLog entity_type = 'alert' | ✅ |
| 2 | AuditLog action = 'create' | ✅ |
| 2 | AuditLog actor = 'risk_engine' | ✅ |
| 2 | no Aadhaar in AuditLog | ✅ |
| 2 | no PAN in AuditLog | ✅ |
| 2 | AuditLog references risk_assessment_id | ✅ |
| 3 | Second assessment returns 201 | ✅ |
| 3 | No duplicate alert created (1 → 1) | ✅ |
| 3 | Unacknowledged alert still exists (1) | ✅ |
| 4 | PATCH /alerts/16 → 200 | ✅ |
| 4 | Alert acknowledged = true | ✅ |
| 4 | Third assessment returns 201 | ✅ |
| 4 | New alert created after acknowledge (2) | ✅ |
| 4 | Historical acknowledged alert preserved (1) | ✅ |
| 5 | MIXED_RISK parcel (PARC016) assessment returns 201 | ✅ |
| 5 | 4 dimensions ≥ 60 (litigation, encumbrance, payment, geospatial) | ✅ |
| 5 | Multiple distinct risk alert types created (4) | ✅ |
| 6 | No orphan risk alerts (0) | ✅ |
| 6 | No orphan alert AuditLogs (0) | ✅ |
| 6 | No null timestamps on risk alerts (0) | ✅ |
| 6 | No sensitive data in alert descriptions (0) | ✅ |
| 6 | No sensitive data in AuditLog (0) | ✅ |
| 7 | No risk alerts without AuditLog (0) | ✅ |
| 7 | No alert AuditLogs without alert (0) | ✅ |

### Key Findings

1. **PARC004 (LITIGATION_RISK scenario)** scored 47 (medium) overall.
   Litigation dimension scored 80 (≥ 60 threshold), triggering a
   `risk_litigation` alert with severity `high`.

2. **Deduplication works correctly**: re-assessing PARC004 with the
   same unresolved conditions did NOT create a duplicate alert.
   The existing unacknowledged alert was preserved.

3. **Acknowledged behavior works correctly**: after acknowledging the
   alert via `PATCH /alerts/16`, a third assessment created a NEW
   alert (because the risk condition persists and the old alert is
   now historical/acknowledged). The historical alert was preserved.

4. **Multiple dimensions generate separate alerts**: PARC016
   (MIXED_RISK) produced 4 qualifying dimensions (litigation,
   encumbrance, payment, geospatial), each generating a separate
   `risk_*` alert type.

5. **Database integrity confirmed**: 0 orphan alerts, 0 orphan
   AuditLogs, 0 null timestamps, 0 sensitive data in descriptions
   or audit metadata.

6. **Total risk alerts after verification**: 9 (across multiple parcels)
7. **Total alert AuditLogs**: 9 (one per alert)

### Full Regression

```
$ pytest tests/
============================= 289 passed in 2.01s ==============================

$ ruff check app/risk/ app/api/v1/endpoints/risk.py
All checks passed!

$ black --check .
All done! ✅ 🍰 ✨
73 files would be left unchanged.

$ mypy app/
Success: no issues found in 55 source files

$ npx tsc --noEmit
(no output = no errors)

$ npx next lint
✔ No ESLint warnings or errors

$ npx next build
✓ All 4 routes compile

$ npm test
ℹ tests 25  ℹ pass 25  ℹ fail 0
```

### Known Limitations (Unchanged)

- **Deduplication is dimension-level** because the existing Alert model
  has no `rule_id` column. Dedup uses `(parcel_id, alert_type)` where
  `alert_type = risk_{dimension}`.
- Browser verification remains BLOCKED (no browser runtime in sandbox).
