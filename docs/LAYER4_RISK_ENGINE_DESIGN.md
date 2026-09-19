# ECLIPSE NEXUS — LAYER 4 / STEP 1
## LAND ACQUISITION RISK INTELLIGENCE — AUDIT & DESIGN

> Status: **DESIGN ONLY** — no implementation code, no migrations, no frontend changes.
> Layer 0–3 preserved. This document defines the architecture for the deterministic, explainable, auditable risk engine.

---

## Table of Contents

1. [Current Risk Architecture](#1-current-risk-architecture)
2. [Existing Risk Fields](#2-existing-risk-fields)
3. [Risk Dimensions](#3-risk-dimensions)
4. [Data Inputs Per Dimension](#4-data-inputs-per-dimension)
5. [Detection Rules](#5-detection-rules)
6. [Scoring Methodology](#6-scoring-methodology)
7. [Weighting Strategy](#7-weighting-strategy)
8. [Thresholds](#8-thresholds)
9. [Missing-Data Handling](#9-missing-data-handling)
10. [Explainability Model](#10-explainability-model)
11. [Auditability Model](#11-auditability-model)
12. [RiskAssessment Evolution Plan](#12-riskassessment-evolution-plan)
13. [Alert Integration Design](#13-alert-integration-design)
14. [API Design](#14-api-design)
15. [Frontend Integration Plan](#15-frontend-integration-plan)
16. [Test Strategy](#16-test-strategy)
17. [Files to Create](#17-files-to-create)
18. [Files to Modify](#18-files-to-modify)
19. [Database Changes Required](#19-database-changes-required)
20. [Implementation Order](#20-implementation-order)
21. [Features NOT Included in Layer 4](#21-features-not-included-in-layer-4)

---

## 1. Current Risk Architecture

### 1.1 What exists today

| Component | Status | Location |
|---|---|---|
| `parcels.risk_score` (Integer, 0-100, nullable) | ✅ EXISTS | `models/parcel.py` line 53 |
| `parcels.ai_explanation` (Text, nullable) | ✅ EXISTS | `models/parcel.py` line 54 |
| `parcels.statutory_recommendation` (Text, nullable) | ✅ EXISTS | `models/parcel.py` line 55 |
| `parcels.satellite_change_alert` (Boolean, default false) | ✅ EXISTS | `models/parcel.py` line 48 |
| `risk_assessments` table (id, parcel_id, risk_score, risk_level, explanation, assessed_at) | ✅ EXISTS | `models/risk_assessment.py` |
| RiskAssessment has `TimestampMixin` (created_at, updated_at) | ✅ EXISTS | `models/risk_assessment.py` line 21 |
| Seed data: 6 scenarios with hardcoded risk scores (15/55/70/60/50/90) | ✅ EXISTS | `seeds/seed_layer1.py` lines 465-471 |
| Seed data: 2 RiskAssessment snapshots per parcel (36 total) | ✅ EXISTS | `seeds/seed_layer1.py` lines 833-862 |
| `GET /api/v1/parcels/{id}/risk` endpoint (lists RiskAssessment snapshots) | ✅ EXISTS | `endpoints/parcels.py` lines 177-191 |
| GIS stats `risk_buckets` (low/medium/high/critical/unknown counts + areas) | ✅ EXISTS | `endpoints/gis.py` lines 46-57, 247-275 |
| Frontend `RiskBadge` component (score → colored pill) | ✅ EXISTS | `components/data/RiskBadge.tsx` |
| Frontend `RiskPanel` (distribution bars + highest-risk list) | ✅ EXISTS | `components/panels/RiskPanel.tsx` |
| Frontend `RiskSection` in parcel detail (risk assessment snapshots) | ✅ EXISTS | `components/panels/sections/RiskSection.tsx` |
| Map `parcels-fill` layer with risk-based coloring via Mapbox `case` expression | ✅ EXISTS | `components/map/ParcelLayer.tsx` lines 80-86 |

### 1.2 What does NOT exist (the gap Layer 4 fills)

| Missing capability | Why it matters |
|---|---|
| **No risk computation engine** | Current risk scores are hardcoded in seed data; no code computes them from facts |
| **No dimension breakdown** | A single 0-100 score with no explanation of *why* |
| **No contributing factors** | The `explanation` field is free-text; no structured list of what was evaluated |
| **No risk rules registry** | Scoring logic is scattered (seed assigns a number; GIS buckets it); no central config |
| **No assessment trigger** | `RiskAssessment` rows are created by seed only; no `POST /risk/assess` endpoint |
| **No confidence / data completeness** | Missing data is treated as 0 risk, not "unknown" |
| **No audit trail of assessment** | `RiskAssessment` has timestamps but no record of *what inputs* were used |
| **No alert generation from risk** | Alerts exist but are seed-only; no link from "risk finding → alert candidate" |

### 1.3 Current risk score flow (Layer 0-3)

```
Seed data assigns a static risk_score (e.g. 15 for CLEAN, 90 for MIXED_RISK)
  ↓
parcels.risk_score column stores it
  ↓
GET /api/v1/parcels/ returns risk_score in each parcel
  ↓
GET /api/v1/parcels/stats buckets parcels by risk_score into low/medium/high/critical
  ↓
Map colors parcels by risk_score via Mapbox case expression
  ↓
RiskBadge shows the score as a colored pill
  ↓
RiskSection shows RiskAssessment snapshots (also seed-computed)
```

**The score is never computed from the underlying data.** It's a static label.

### 1.4 Target risk score flow (Layer 4)

```
Facts (parcels, owners, mutations, encumbrances, litigation, awards, payments, documents, actions)
  ↓
Risk Engine evaluates 9 dimensions using deterministic rules
  ↓
Each dimension produces: { score: 0-100, weight, factors: [...], missing_data: [...] }
  ↓
Weighted aggregate → overall_score (0-100) → risk_level
  ↓
RiskAssessment row written with structured explanation (JSON)
  ↓
GET /api/v1/parcels/{id}/risk returns the latest assessment with dimension breakdown
  ↓
Frontend shows: overall score + per-dimension bars + contributing factors + confidence
  ↓
Risk findings above threshold → Alert candidates → Alert records (future)
```

---

## 2. Existing Risk Fields

### 2.1 On the `parcels` table

| Field | Type | Nullable | Current use | Layer 4 use |
|---|---|---|---|---|
| `risk_score` | Integer | Yes | Static seed value (0-100) | **Cached** overall risk score (written by the engine) |
| `ai_explanation` | Text | Yes | Free-text from seed | **Replaced** by structured explanation JSON (stored in RiskAssessment, not parcels) |
| `statutory_recommendation` | Text | Yes | Free-text from seed | Retained as-is; the engine may populate it |
| `satellite_change_alert` | Boolean | No (default false) | Flag from seed | Input to the GIS risk dimension |

### 2.2 On the `risk_assessments` table

| Field | Type | Nullable | Current use | Layer 4 use |
|---|---|---|---|---|
| `id` | Integer PK | No | — | — |
| `parcel_id` | Integer FK → parcels | No | — | — |
| `risk_score` | Integer (0-100, CHECK) | No | Seed-computed snapshot | **Engine-computed** overall score |
| `risk_level` | String(20) | Yes | "low"/"medium"/"high"/"critical" | Same, engine-derived from score |
| `explanation` | Text | Yes | Free-text | **Extended** to JSON string with structured factors |
| `assessed_at` | DateTime(tz) | No | Seed timestamp | Engine run timestamp |
| `created_at` | DateTime(tz) | No | Auto | Auto |
| `updated_at` | DateTime(tz) | No | Auto | Auto |

### 2.3 On the `alerts` table

| Field | Type | Current use | Layer 4 use |
|---|---|---|---|
| `alert_type` | String(50) | Seed: "satellite_change", "boundary_dispute", "encroachment" | Extended with risk-derived types: `"risk_ownership"`, `"risk_litigation"`, etc. |
| `severity` | String(20) | Seed: "low"/"medium"/"high"/"critical" | Derived from risk dimension score |
| `description` | Text | Free-text | Auto-generated from risk finding |
| `acknowledged` | Boolean | False | Unchanged |

---

## 3. Risk Dimensions

Nine dimensions, each independently scored 0-100, then weighted to produce the overall score.

| # | Dimension | Key | Weight | Data source |
|---|---|---|---|---|
| 1 | Ownership Risk | `ownership` | 15% | `parcels` + `parcel_owners` + `owners` |
| 2 | Litigation Risk | `litigation` | 20% | `litigation_cases` |
| 3 | Encumbrance Risk | `encumbrance` | 15% | `encumbrances` |
| 4 | Mutation / Title-Chain Risk | `mutation` | 10% | `mutations` |
| 5 | Compensation Risk | `compensation` | 10% | `awards` |
| 6 | Payment Risk | `payment` | 15% | `awards` + `payments` |
| 7 | Document / Verification Risk | `document` | 5% | `documents` |
| 8 | Geospatial Risk | `geospatial` | 5% | `parcels.satellite_change_alert` + `alerts` |
| 9 | Procedural / Action Risk | `procedural` | 5% | `officer_actions` |

**Total weight: 100%**

Weights are configurable and stored in a central registry (see §7).

---

## 4. Data Inputs Per Dimension

### 4.1 Ownership Risk

**Input tables:** `parcels`, `parcel_owners`, `owners`

**Input fields:**
- `parcel_owners` count for the parcel (number of owners)
- `parcel_owners.share_percentage` (does it sum to 100%?)
- `parcel_owners.role` (primary / co_owner / etc.)
- `owners.aadhaar_number` (is it null? → identity not verified)
- `owners.pan_number` (is it null? → identity not verified)
- `parcels.owner_name` (denormalized; cross-check against `parcel_owners`)

### 4.2 Litigation Risk

**Input table:** `litigation_cases`

**Input fields:**
- Count of cases where `status = 'pending'`
- Count of cases where `status = 'disposed'` (reduces risk)
- `filed_date` (how old is the case?)
- `court_name` (higher court = higher severity — heuristic)
- `summary` (free-text; not parsed in Layer 4, reserved for AI later)

### 4.3 Encumbrance Risk

**Input table:** `encumbrances`

**Input fields:**
- Count of encumbrances where `status = 'active'`
- `encumbrance_type` (mortgage / lien / easement / restriction — different severities)
- `amount` (encumbrance amount relative to `parcels.award_amount`)

### 4.4 Mutation / Title-Chain Risk

**Input table:** `mutations`

**Input fields:**
- Count of mutations (more = higher risk)
- `mutation_date` (recent mutations within 365 days = higher risk)
- `mutation_type` (sale / inheritance / partition / gift — different risk profiles)
- `document_ref` (null = unverified mutation)
- Gaps in the chain (if `from_owner` of mutation N+1 doesn't match `to_owner` of mutation N)

### 4.5 Compensation Risk

**Input table:** `awards`

**Input fields:**
- Whether an award exists at all (no award + acquisition in progress = risk)
- `award_amount` (is it null or zero?)
- `award.status` (issued / contested / withdrawn)
- `award.authority` (null = unknown authority)

### 4.6 Payment Risk

**Input tables:** `awards`, `payments`

**Input fields:**
- `SUM(payments.amount)` vs `award.award_amount` (ratio)
- `payments.status` (pending payments = risk)
- Days since `award.award_date` without full payment (delay = risk)
- Count of payments (0 payments on an issued award = high risk)

### 4.7 Document / Verification Risk

**Input table:** `documents`

**Input fields:**
- Count of documents (0 documents = high risk)
- `document_type` coverage (is there at least a `title_deed`?)
- `documents.file_ref` (null/empty = missing)
- (OCR/verification state is NOT available in Layer 1 — reserved for future layers)

### 4.8 Geospatial Risk

**Input tables:** `parcels`, `alerts`

**Input fields:**
- `parcels.satellite_change_alert` (boolean flag)
- `parcels.geometry` (null geometry = unlocated parcel = risk)
- Count of active alerts where `alert_type IN ('satellite_change', 'boundary_dispute', 'encroachment')` and `acknowledged = false`

**IMPORTANT:** No external satellite data, no hazard APIs, no satellite imagery analysis. Only the existing boolean flag and alert records.

### 4.9 Procedural / Action Risk

**Input table:** `officer_actions`

**Input fields:**
- Count of `officer_actions` (0 actions on an in-progress parcel = risk)
- Most recent `action_date` (stale = risk; no action in 90+ days = risk)
- `action_type` distribution (only inspections, no decisions = risk)
- Whether a `decision` action exists (no decision on a parcel with an award = risk)

---

## 5. Detection Rules

Each dimension has a set of detection rules. A rule evaluates the facts and produces a **finding** — a structured record with a severity and a point contribution.

### Rule structure

```python
@dataclass
class RiskFinding:
    dimension: str           # "ownership", "litigation", etc.
    rule_id: str              # "OWN-001", "LIT-001", etc.
    severity: str             # "info", "low", "medium", "high", "critical"
    points: int               # 0-100 contribution to the dimension score
    description: str          # Human-readable explanation
    evidence: dict            # Structured facts that triggered the rule
    missing_data: list[str]   # Fields that were null/unavailable
```

### 5.1 Ownership rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| OWN-001 | `count(parcel_owners) > 3` | high | 60 | "Parcel has {N} owners — potential ownership dispute" |
| OWN-002 | `count(parcel_owners) == 0` | critical | 80 | "No owners recorded — title unclear" |
| OWN-003 | `sum(share_percentage) != 100` | high | 50 | "Ownership shares sum to {X}% — incomplete or conflicting ownership" |
| OWN-004 | Any owner has null `aadhaar_number` AND null `pan_number` | medium | 30 | "Owner {name} has no government ID verified" |
| OWN-005 | `parcels.owner_name` is null | medium | 25 | "Owner name not recorded on parcel" |

### 5.2 Litigation rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| LIT-001 | `count(litigation_cases WHERE status='pending') >= 2` | critical | 90 | "{N} pending court cases" |
| LIT-002 | `count(litigation_cases WHERE status='pending') == 1` | high | 60 | "1 pending court case: {case_number}" |
| LIT-003 | `exists(litigation_cases WHERE status='disposed')` | info | -10 | "Previous case disposed (risk reduction)" |
| LIT-004 | `filed_date < today - 730 days` AND status='pending' | high | +20 | "Case pending for >2 years" |

### 5.3 Encumbrance rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| ENC-001 | `count(encumbrances WHERE status='active') >= 2` | high | 70 | "{N} active encumbrances" |
| ENC-002 | `count(encumbrances WHERE status='active') == 1` | medium | 40 | "1 active encumbrance: {type}" |
| ENC-003 | `exists(encumbrances WHERE type='lien' AND status='active')` | high | +20 | "Active lien (court-ordered)" |
| ENC-004 | `encumbrance.amount > award.award_amount` | medium | +15 | "Encumbrance exceeds award amount" |

### 5.4 Mutation rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| MUT-001 | `count(mutations) >= 4` | high | 60 | "{N} mutations — title chain is complex" |
| MUT-002 | `exists(mutations WHERE mutation_date > today - 365)` | medium | 35 | "Recent mutation within 1 year" |
| MUT-003 | `exists(mutations WHERE document_ref IS NULL)` | medium | 30 | "Unverified mutation (no document reference)" |
| MUT-004 | Chain gap: `to_owner` of mutation N != `from_owner` of mutation N+1 | high | 45 | "Title chain gap detected" |

### 5.5 Compensation rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| CMP-001 | `count(awards) == 0` AND parcel has project_id | medium | 40 | "No acquisition award issued yet" |
| CMP-002 | `award.award_amount IS NULL` or `= 0` | high | 50 | "Award amount not determined" |
| CMP-003 | `award.status = 'contested'` | high | 60 | "Award is contested" |

### 5.6 Payment rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| PAY-001 | `count(payments) == 0` AND `award.status = 'issued'` | high | 70 | "No payments made against issued award" |
| PAY-002 | `sum(payments.amount) < award.award_amount` | medium | 45 | "Partial payment: {paid}% of award disbursed" |
| PAY-003 | `exists(payments WHERE status='pending')` | medium | 35 | "{N} payments pending" |
| PAY-004 | `days_since(award.award_date) > 180` AND `paid < awarded` | high | +20 | "Payment delay >6 months" |

### 5.7 Document rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| DOC-001 | `count(documents) == 0` | high | 60 | "No documents attached" |
| DOC-002 | `NOT exists(documents WHERE type='title_deed')` | medium | 35 | "No title deed on file" |
| DOC-003 | `exists(documents WHERE file_ref IS NULL)` | low | 15 | "Document with missing file reference" |

### 5.8 Geospatial rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| GEO-001 | `parcels.satellite_change_alert = true` | high | 60 | "Satellite change detected" |
| GEO-002 | `parcels.geometry IS NULL` | medium | 40 | "Parcel has no mapped geometry" |
| GEO-003 | `count(alerts WHERE acknowledged=false AND type IN (...)) >= 1` | medium | 35 | "{N} unacknowledged spatial alerts" |

### 5.9 Procedural rules

| Rule ID | Condition | Severity | Points | Description |
|---|---|---|---|---|
| PRO-001 | `count(officer_actions) == 0` AND `exists(awards)` | medium | 40 | "No officer actions recorded despite active acquisition" |
| PRO-002 | `max(officer_actions.action_date) < today - 90` | medium | 35 | "No officer action in 90+ days" |
| PRO-003 | `NOT exists(officer_actions WHERE type='decision')` AND `exists(awards)` | medium | 30 | "No decision recorded despite issued award" |

---

## 6. Scoring Methodology

### 6.1 Per-dimension scoring

Each dimension's score is the **sum of all finding points**, clamped to [0, 100]:

```python
dimension_score = clamp(sum(finding.points for finding in findings), 0, 100)
```

Negative points (risk reductions, e.g., LIT-003 for disposed cases) reduce the score but never below 0.

### 6.2 Overall score

Weighted average of all 9 dimension scores:

```python
overall_score = sum(dimension_score[i] * weight[i] for i in dimensions) / sum(weights)
```

Clamped to [0, 100]. Rounded to the nearest integer.

### 6.3 Risk level

```python
if overall_score <= 29: level = "low"
elif overall_score <= 59: level = "medium"
elif overall_score <= 84: level = "high"
else: level = "critical"
```

### 6.4 Confidence / data completeness

Each dimension tracks which input fields were null/unavailable:

```python
confidence = 1.0 - (count(missing_fields) / total_fields_evaluated)
```

Overall confidence is the average of per-dimension confidence. If confidence < 0.5, the risk_level is annotated as `"{level} (low confidence)"`.

---

## 7. Weighting Strategy

### 7.1 Central registry

All weights and thresholds are defined in a single Python module:

```python
# app/risk/config.py

RISK_DIMENSIONS = {
    "ownership":    {"weight": 0.15, "label": "Ownership Risk"},
    "litigation":   {"weight": 0.20, "label": "Litigation Risk"},
    "encumbrance":  {"weight": 0.15, "label": "Encumbrance Risk"},
    "mutation":     {"weight": 0.10, "label": "Mutation / Title-Chain Risk"},
    "compensation": {"weight": 0.10, "label": "Compensation Risk"},
    "payment":      {"weight": 0.15, "label": "Payment Risk"},
    "document":     {"weight": 0.05, "label": "Document / Verification Risk"},
    "geospatial":   {"weight": 0.05, "label": "Geospatial Risk"},
    "procedural":   {"weight": 0.05, "label": "Procedural / Action Risk"},
}

RISK_THRESHOLDS = {
    "low": 29,
    "medium": 59,
    "high": 84,
    # 85+ = critical
}
```

### 7.2 Configurability

Weights and thresholds are **Python constants**, not database values. This avoids a migration and keeps the config version-controlled. A future layer could move them to a database table if runtime configurability is needed.

---

## 8. Thresholds

| Threshold | Value | Usage |
|---|---|---|
| LOW / MEDIUM boundary | 30 | `risk_score < 30` → low |
| MEDIUM / HIGH boundary | 60 | `risk_score < 60` → medium |
| HIGH / CRITICAL boundary | 85 | `risk_score < 85` → high; else critical |
| Alert generation threshold | 60 | Dimensions scoring ≥ 60 generate alert candidates |
| Stale action threshold | 90 days | No officer action in 90 days = procedural risk |
| Recent mutation threshold | 365 days | Mutation within 1 year = elevated risk |
| Payment delay threshold | 180 days | Award unpaid for >6 months = elevated risk |

All thresholds are defined in `app/risk/config.py`.

---

## 9. Missing-Data Handling

**Principle:** Missing data is NEVER silently treated as zero risk.

| Scenario | Behavior |
|---|---|
| `parcels.risk_score` is null | The engine computes a new score; the cached value is ignored |
| No `parcel_owners` rows | OWN-002 fires: "No owners recorded — title unclear" (80 points) |
| No `litigation_cases` rows | No litigation findings → dimension score = 0 (low risk) — this is correct (no litigation = low litigation risk) |
| No `encumbrances` rows | No encumbrance findings → dimension score = 0 (low risk) |
| No `mutations` rows | No mutation findings → dimension score = 0 (low risk) |
| No `awards` rows | CMP-001 fires if parcel has a project_id; otherwise score = 0 |
| No `payments` rows | PAY-001 fires if an award exists |
| No `documents` rows | DOC-001 fires: "No documents attached" (60 points) |
| No `officer_actions` rows | PRO-001 fires if an award exists |
| `parcels.geometry` is null | GEO-002 fires: "Parcel has no mapped geometry" (40 points) |
| `owners.aadhaar_number` is null | OWN-004 fires (if PAN is also null) |
| Any `mutation.document_ref` is null | MUT-003 fires |

The `missing_data` list in each `RiskFinding` records which fields were null, so the UI can display a "data completeness" indicator.

---

## 10. Explainability Model

### 10.1 The fact → rule → score chain

Every risk score is traceable:

```
FACT:    2 pending litigation cases exist for parcel PARC002
  ↓
RULE:    LIT-001: "≥2 pending cases → 90 points"
  ↓
FINDING: { dimension: "litigation", rule_id: "LIT-001", points: 90,
           description: "2 pending court cases",
           evidence: { pending_count: 2, case_numbers: ["CIV-2024-001", ...] } }
  ↓
DIMENSION SCORE: litigation_score = clamp(90, 0, 100) = 90
  ↓
OVERALL:  90 × 0.20 (litigation weight) = 18.0 contribution to overall
```

### 10.2 Structured explanation format

The `RiskAssessment.explanation` field stores a JSON string:

```json
{
  "overall_score": 75,
  "risk_level": "high",
  "confidence": 0.87,
  "dimensions": {
    "litigation": {
      "score": 90,
      "weight": 0.20,
      "contribution": 18.0,
      "findings": [
        {
          "rule_id": "LIT-001",
          "severity": "critical",
          "points": 90,
          "description": "2 pending court cases",
          "evidence": { "pending_count": 2, "case_numbers": ["CIV-2024-001"] },
          "missing_data": []
        }
      ]
    },
    "ownership": { ... },
    ...
  }
}
```

### 10.3 UI presentation

The frontend renders this as:
- Overall score + level badge (existing `RiskBadge`)
- Per-dimension progress bars (new)
- Expandable factor list per dimension (new)
- Confidence indicator (new)
- "Last assessed" timestamp (existing `assessed_at`)

---

## 11. Auditability Model

### 11.1 What is auditable

| What | Where | How |
|---|---|---|
| Every assessment run | `risk_assessments` table | New row per run (immutable snapshot) |
| What inputs were used | `RiskAssessment.explanation` JSON | Contains all findings + evidence |
| When it was evaluated | `risk_assessments.assessed_at` | Server-set timestamp |
| Who/what triggered it | `audit_logs` table | `entity_type="risk_assessment"`, `action="create"`, `actor="system"` or user |
| Assessment history | Multiple `risk_assessments` rows per parcel | Ordered by `assessed_at DESC` |

### 11.2 Audit log entry on assessment

When the engine creates a `RiskAssessment`, it also writes an `AuditLog` row:

```python
AuditLog(
    entity_type="risk_assessment",
    entity_id=<new_risk_assessment.id>,
    action="create",
    changes=json.dumps({
        "parcel_id": parcel.id,
        "overall_score": overall_score,
        "risk_level": risk_level,
        "triggered_by": "manual" | "scheduled",
    }),
    actor="risk_engine",
)
```

---

## 12. RiskAssessment Evolution Plan

### 12.1 Current model (Layer 1)

```python
class RiskAssessment(TimestampMixin, Base):
    id: int (PK)
    parcel_id: int (FK → parcels)
    risk_score: int (0-100, CHECK)
    risk_level: str | None
    explanation: Text | None  # free-text
    assessed_at: DateTime(tz)
```

### 12.2 What needs to change

**Option A (preferred — no migration):** Store the structured explanation as a JSON string in the existing `explanation` Text column. No schema change needed. The Pydantic schema deserializes it on read.

**Option B (additive migration — future):** Add a `factors` JSONB column for structured querying. Not needed for Layer 4; the Text column is sufficient for the hackathon MVP.

### 12.3 Recommendation

**Use Option A.** No migration, no new columns. The `explanation` Text field already exists and is large enough for the JSON payload (typically 2-5 KB per assessment). The Pydantic schema handles JSON serialization/deserialization transparently.

### 12.4 New: RiskAssessmentSnapshot schema

A new Pydantic schema that wraps the existing `RiskAssessment` and adds the structured explanation:

```python
class RiskFactor(BaseModel):
    rule_id: str
    severity: str
    points: int
    description: str
    evidence: dict[str, Any]
    missing_data: list[str]

class DimensionResult(BaseModel):
    score: int  # 0-100
    weight: float
    contribution: float
    findings: list[RiskFactor]

class RiskAssessmentSnapshot(BaseModel):
    overall_score: int
    risk_level: str
    confidence: float
    dimensions: dict[str, DimensionResult]
    assessed_at: datetime
```

---

## 13. Alert Integration Design

### 13.1 Risk finding → alert candidate flow

```
Risk Engine evaluates parcel
  ↓
Dimension score ≥ 60 (alert threshold)
  ↓
Generate alert candidate: { parcel_id, alert_type: "risk_{dimension}", severity: from_score, description: from_finding }
  ↓
Check if an unacknowledged alert of the same type already exists for this parcel
  ↓
If not: create Alert record
  ↓
If yes: update the existing alert's description (don't duplicate)
```

### 13.2 Alert types from risk dimensions

| Dimension | Alert type | Severity mapping |
|---|---|---|
| Ownership | `risk_ownership` | score ≥ 85 → critical; ≥ 60 → high |
| Litigation | `risk_litigation` | score ≥ 85 → critical; ≥ 60 → high |
| Encumbrance | `risk_encumbrance` | score ≥ 85 → critical; ≥ 60 → high |
| Mutation | `risk_mutation` | score ≥ 85 → critical; ≥ 60 → high |
| Compensation | `risk_compensation` | score ≥ 85 → critical; ≥ 60 → high |
| Payment | `risk_payment` | score ≥ 85 → critical; ≥ 60 → high |
| Document | `risk_document` | score ≥ 85 → critical; ≥ 60 → high |
| Geospatial | `risk_geospatial` | score ≥ 85 → critical; ≥ 60 → high |
| Procedural | `risk_procedural` | score ≥ 85 → critical; ≥ 60 → high |

### 13.3 NOT implemented in Layer 4

Alert generation is **designed** but **not implemented** in Layer 4 Step 1. It belongs to a later Layer 4 step. The design is documented here so the engine can be built to produce the right outputs.

---

## 14. API Design

### 14.1 Existing endpoints (no change needed)

| Endpoint | Status |
|---|---|
| `GET /api/v1/parcels/{parcel_id}/risk` | ✅ EXISTS — returns list of `RiskAssessment` snapshots. Layer 4 enriches the `explanation` field with structured JSON. |

### 14.2 New endpoints (design only — not implemented in Step 1)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/parcels/{parcel_id}/risk/assess` | Trigger a new risk assessment for a single parcel. Returns the new `RiskAssessmentSnapshot`. |
| `GET` | `/api/v1/parcels/{parcel_id}/risk/latest` | Returns only the most recent assessment (with structured explanation). |
| `GET` | `/api/v1/risk/summary?project_id=&west=&south=&east=&north=` | Returns aggregated risk stats (dimension averages, risk-level distribution) for a viewport or project. |

### 14.3 Response shape for `GET /parcels/{id}/risk/latest`

```json
{
  "parcel_id": "PARC001",
  "overall_score": 25,
  "risk_level": "low",
  "confidence": 0.92,
  "assessed_at": "2024-06-15T10:30:00Z",
  "dimensions": {
    "ownership": {
      "score": 30,
      "weight": 0.15,
      "contribution": 4.5,
      "findings": [
        {
          "rule_id": "OWN-004",
          "severity": "medium",
          "points": 30,
          "description": "Owner Test Owner Alpha has no government ID verified",
          "evidence": { "owner_name": "Test Owner Alpha", "aadhaar_null": true, "pan_null": true },
          "missing_data": ["aadhaar_number", "pan_number"]
        }
      ]
    },
    "litigation": { "score": 0, "weight": 0.20, "contribution": 0, "findings": [] },
    ...
  }
}
```

---

## 15. Frontend Integration Plan

### 15.1 What changes later (NOT in Step 1)

| Component | Current state | Layer 4 change |
|---|---|---|
| `RiskBadge` | Shows score as colored pill | Unchanged — still works with the engine-computed score |
| `RiskPanel` | Shows distribution bars + highest-risk list | Unchanged — the score is still a 0-100 integer; the bars work |
| `RiskSection` | Shows `RiskAssessment` snapshots | **Extended** — parse `explanation` JSON and render dimension breakdown |
| `ParcelHeader` | Shows overall RiskBadge | Unchanged |
| Map `parcels-fill` | Colors by `risk_score` | Unchanged — the engine writes the score back to `parcels.risk_score` |
| `OverviewPanel` | Shows risk distribution from stats | Unchanged — the stats endpoint still buckets by `risk_score` |
| **NEW: `RiskBreakdown`** | Does not exist | New component showing per-dimension bars + expandable factors |
| **NEW: `RiskConfidence`** | Does not exist | New component showing data completeness indicator |

### 15.2 New frontend types

```typescript
interface RiskFactor {
  rule_id: string;
  severity: string;
  points: number;
  description: string;
  evidence: Record<string, unknown>;
  missing_data: string[];
}

interface DimensionResult {
  score: number;
  weight: number;
  contribution: number;
  findings: RiskFactor[];
}

interface RiskAssessmentSnapshot {
  parcel_id: string;
  overall_score: number;
  risk_level: string;
  confidence: number;
  assessed_at: string;
  dimensions: Record<string, DimensionResult>;
}
```

---

## 16. Test Strategy

### 16.1 Unit tests (deterministic rule evaluation)

| Test | Description |
|---|---|
| Each rule fires correctly given the right facts | OWN-001 through PRO-003 |
| Dimension scores clamp to [0, 100] | Sum of points > 100 → clamped |
| Overall score = weighted sum | Verify against known inputs |
| Missing data produces findings with `missing_data` list | OWN-004 when aadhaar + pan are null |
| Confidence calculation | Ratio of missing fields |
| Determinism: same inputs → same score | Run twice, compare |

### 16.2 Integration tests (real PostGIS data)

| Test | Description |
|---|---|
| Assess PARC001 (CLEAN scenario) | Score should be low (< 30) |
| Assess PARC002 (MUTATION_RISK) | Score should be medium-high |
| Assess a MIXED_RISK parcel | Score should be high/critical (≥ 60) |
| `POST /risk/assess` creates a RiskAssessment row | Verify DB write |
| `GET /risk/latest` returns structured explanation | Verify JSON shape |
| AuditLog row created on assessment | Verify audit trail |

### 16.3 Regression tests

| Test | Description |
|---|---|
| Existing `GET /parcels/{id}/risk` still returns list | Backward compatible |
| Existing GIS stats `risk_buckets` still work | Score is still 0-100 integer |
| Existing frontend RiskBadge still renders | Score shape unchanged |

---

## 17. Files to Create

### Backend (7 new files)

| File | Purpose |
|---|---|
| `backend/app/risk/__init__.py` | Risk engine package |
| `backend/app/risk/config.py` | Central registry of weights, thresholds, dimension definitions |
| `backend/app/risk/engine.py` | The `RiskEngine` class — orchestrates dimension evaluation, aggregates scores |
| `backend/app/risk/rules.py` | The 9 dimension evaluators + ~30 rule implementations |
| `backend/app/risk/models.py` | Pydantic models: `RiskFinding`, `DimensionResult`, `RiskAssessmentSnapshot` |
| `backend/app/api/v1/endpoints/risk.py` | New endpoints: `POST /risk/assess`, `GET /risk/latest`, `GET /risk/summary` |
| `backend/tests/test_layer4_risk.py` | Unit + integration tests |

### Frontend (3 new files, later step)

| File | Purpose |
|---|---|
| `frontend/src/types/risk.ts` | `RiskFactor`, `DimensionResult`, `RiskAssessmentSnapshot` types |
| `frontend/src/components/panels/sections/RiskBreakdown.tsx` | Per-dimension bars + expandable factors |
| `frontend/src/components/panels/sections/RiskConfidence.tsx` | Data completeness indicator |

---

## 18. Files to Modify

### Backend (3 files — additive)

| File | Change |
|---|---|
| `backend/app/api/v1/api.py` | Register the `risk` router |
| `backend/app/schemas/risk_assessment.py` | Add `RiskAssessmentSnapshot` schema (additive; existing `RiskAssessment` schema unchanged) |
| `backend/app/schemas/__init__.py` | Export new schemas |

### Frontend (3 files — additive, later step)

| File | Change |
|---|---|
| `frontend/src/types/api.ts` | Add risk snapshot types |
| `frontend/src/components/panels/sections/RiskSection.tsx` | Parse `explanation` JSON and render `<RiskBreakdown />` |
| `frontend/src/hooks/useParcelDetail.ts` | Optionally fetch `/risk/latest` in parallel |

---

## 19. Database Changes Required

### 19.1 None required for Layer 4 Step 1

The existing `risk_assessments` table is sufficient:
- `explanation` (Text) stores the structured JSON payload
- `risk_score` (Integer 0-100) stores the overall score
- `risk_level` (String) stores the level
- `assessed_at` (DateTime) stores the timestamp

No new columns. No new tables. No migration.

### 19.2 Future consideration (NOT in Layer 4)

If structured querying of risk factors is needed (e.g., "show all parcels where OWN-004 fired"), a future migration could add a `factors JSONB` column. Not needed for the hackathon MVP.

---

## 20. Implementation Order

### Phase 4.0 — Risk engine core (backend only, no API)

1. Create `backend/app/risk/config.py` — weights, thresholds, dimension definitions
2. Create `backend/app/risk/models.py` — `RiskFinding`, `DimensionResult`, `RiskAssessmentSnapshot`
3. Create `backend/app/risk/rules.py` — 9 dimension evaluators with ~30 rules
4. Create `backend/app/risk/engine.py` — `RiskEngine.assess(parcel_id) → RiskAssessmentSnapshot`
5. Write `backend/tests/test_layer4_risk.py` — unit tests for each rule + integration tests
6. Run `ruff`, `black`, `pytest` — verify no regressions

### Phase 4.1 — Risk API endpoints

7. Create `backend/app/api/v1/endpoints/risk.py` — `POST /risk/assess`, `GET /risk/latest`, `GET /risk/summary`
8. Register risk router in `backend/app/api/v1/api.py`
9. Add `RiskAssessmentSnapshot` to `backend/app/schemas/risk_assessment.py`
10. Write endpoint tests (mocked + real PostGIS)
11. Run full backend test suite

### Phase 4.2 — Real PostGIS verification

12. Start PostgreSQL/PostGIS
13. Run `POST /api/v1/parcels/PARC001/risk/assess` against real data
14. Verify the computed score matches expectations for each scenario
15. SQL cross-check: verify findings reference real data

### Phase 4.3 — Frontend integration (later step)

16. Add risk snapshot types to `frontend/src/types/api.ts`
17. Create `RiskBreakdown` component
18. Update `RiskSection` to parse and display structured explanation
19. Run `tsc`, `lint`, `build`

### Phase 4.4 — Alert generation (later step)

20. Implement risk → alert candidate flow (§13)
21. Write tests for alert generation
22. Verify alerts appear in the AlertPanel

---

## 21. Features NOT Included in Layer 4

| Feature | Why excluded | Future layer |
|---|---|---|
| **LLM / AI risk scoring** | Layer 4 is deterministic; no black-box scores | Layer 5+ |
| **AI explanation / copilot** | Layer 4 produces structured explanations; no LLM prose | Layer 5+ |
| **Satellite imagery analysis** | No external satellite data; only the existing boolean flag | Layer 6+ |
| **eCourts / Bhoomi / BhuNaksha integration** | No external government APIs | Layer 6+ |
| **OCR / document verification** | No document content analysis; only metadata (type, file_ref) | Layer 6+ |
| **RAG / vector search** | No embeddings; no semantic risk matching | Layer 5+ |
| **Predictive risk modelling** | No ML models; no forecasting | Layer 7+ |
| **Real-time alert streaming** | Alerts are generated on assessment, not pushed | Layer 6+ |
| **Risk weight runtime configuration** | Weights are Python constants, not DB-driven | Future |
| **Risk audit dashboard** | AuditLog rows are written but no dedicated UI | Layer 5+ |
| **Multi-tenant risk profiles** | Single project scope; no per-tenant rules | Future |
| **Risk score history charts** | Multiple RiskAssessment rows exist but no chart UI | Layer 5+ |

---

## Summary

Layer 4 transforms the existing factual land records into a **transparent, explainable, deterministic** parcel-level risk assessment.

**Key design principles:**
- **Facts → Rules → Score** — every score is traceable to specific data
- **9 dimensions** — ownership, litigation, encumbrance, mutation, compensation, payment, document, geospatial, procedural
- **~30 detection rules** — each with a rule ID, severity, points, and evidence
- **Weighted aggregation** — configurable weights in a central registry
- **Missing data is explicit** — never silently treated as zero risk
- **Structured explanation** — JSON payload in the existing `explanation` Text column (no migration)
- **Auditable** — every assessment writes a RiskAssessment row + an AuditLog entry
- **No AI** — fully deterministic; no LLM, no embeddings, no RAG
- **No external data** — only existing Layer 1/3 data

**Total surface:**
- 7 new backend files (engine + rules + config + models + endpoints + tests)
- 3 new frontend files (types + 2 components, later step)
- 3 backend files modified (additive)
- 3 frontend files modified (additive, later step)
- 0 database migrations
- 0 new dependencies
- 0 breaking changes

---

**END OF LAYER 4 RISK ENGINE DESIGN DOCUMENT.**
Implementation has NOT started.
