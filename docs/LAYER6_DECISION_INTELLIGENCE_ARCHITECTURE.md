# ECLIPSE NEXUS — LAYER 6 / STEP 1
## DECISION INTELLIGENCE ARCHITECTURE & DATA CONTRACT

---

## 1. Executive Summary

Layer 6 introduces **Decision Intelligence** — a deterministic,
explainable, evidence-backed layer that transforms the existing
authoritative RiskEngine output, persisted DocumentEvidence, Evidence
Quality, active Alerts, and parcel procedural status into a transparent
**Decision Intelligence Snapshot**.

The snapshot answers:

> "Given the verified system state, what is the parcel's decision
> readiness — and what evidence supports that assessment?"

**Critical design principle:** Decision Intelligence is NOT predictive
AI, NOT autonomous government decision-making, NOT legal advice, and
NOT a replacement for a human decision-maker. It is a transparent
aggregation layer that consumes authoritative upstream outputs and
presents them in a decision-ready format.

**RiskEngine authority preserved:** Layer 6 NEVER recalculates
risk_score, risk_level, risk dimensions, or alerts. It CONSUMES the
latest `RiskAssessment` row and interprets its findings in the context
of evidence quality and procedural readiness.

**Zero migrations in Step 1.** The architecture favours a
computed-on-demand model (Option A) — the Decision Intelligence
Snapshot is calculated from existing data on each API request, with
no persistence required for Step 2. Persistence can be added in a
future step if auditability demands it.

---

## 2. Current System Baseline

### Inspected components

| Component | Location | Status |
|---|---|---|
| RiskEngine | `backend/app/risk/engine.py` | LOCKED — 9 dimensions, 32+1 rules |
| RiskAssessment | `backend/app/models/risk_assessment.py` | LOCKED — `risk_score`, `risk_level`, `explanation` (JSON), `assessed_at` |
| RiskAssessmentSnapshot | `backend/app/risk/models.py` | LOCKED — `overall_score`, `risk_level`, `confidence`, `dimensions`, `evidence_provenance` |
| RiskFinding | `backend/app/risk/models.py` | LOCKED — `dimension`, `rule_id`, `severity`, `points`, `description`, `evidence`, `missing_data` |
| Parcel | `backend/app/models/parcel.py` | LOCKED — `risk_score`, `ai_explanation`, `statutory_recommendation`, `officer_action`, `satellite_change_alert` |
| Alert | `backend/app/models/alert.py` | LOCKED — `alert_type`, `severity`, `description`, `triggered_at`, `acknowledged` |
| AuditLog | `backend/app/models/audit_log.py` | LOCKED — `entity_type`, `entity_id`, `action`, `changes`, `actor` |
| DocumentEvidence | `backend/app/models/document_evidence.py` | LOCKED — versioned, JSONB fields, provenance |
| EvidenceQuality | `backend/app/intelligence/evidence_quality.py` | LOCKED — 4-tier (high/medium/low/insufficient) |
| EvidenceAdapter | `backend/app/risk/evidence_adapter.py` | LOCKED — quality-gated boolean facts + provenance |
| EvidencePersistenceService | `backend/app/intelligence/evidence_service.py` | LOCKED |
| EvidenceQualityService | `backend/app/intelligence/evidence_quality_service.py` | LOCKED |
| Frontend Evidence UI | `frontend/src/components/panels/sections/` | LOCKED — DocumentEvidenceSection + EvidenceDetail + EvidenceQualityPanel |
| Frontend Risk UI | `frontend/src/components/panels/sections/RiskIntelligenceSection.tsx` | LOCKED |

### Existing API routes (authoritative — will NOT be duplicated)

```
GET    /api/v1/parcels/{parcel_id}                           — parcel detail
GET    /api/v1/parcels/{parcel_id}/documents                  — document list
POST   /api/v1/documents/{document_id}/extract                 — on-demand extraction
POST   /api/v1/parcels/{parcel_id}/documents/extract          — bulk extraction
POST   /api/v1/documents/{document_id}/evidence               — persist evidence
GET    /api/v1/documents/{document_id}/evidence               — evidence history
GET    /api/v1/documents/{document_id}/evidence/latest       — latest evidence
GET    /api/v1/parcels/{parcel_id}/evidence                   — parcel evidence view
GET    /api/v1/documents/{document_id}/evidence/latest/quality — latest quality
GET    /api/v1/documents/{document_id}/evidence/{evidence_id}/quality — historical quality
GET    /api/v1/parcels/{parcel_id}/evidence/quality           — parcel quality summary
POST   /api/v1/parcels/{parcel_id}/risk/assess                — risk assessment
GET    /api/v1/parcels/{parcel_id}/risk/latest                — latest risk
GET    /api/v1/risk/summary                                   — risk summary
```

### RiskEngine config (LOCKED)

```
9 dimensions: ownership(0.15), litigation(0.20), encumbrance(0.15),
  mutation(0.10), compensation(0.10), payment(0.15),
  document(0.05), geospatial(0.05), procedural(0.05)
ALERT_THRESHOLD = 60
32 existing rules + 1 new DOC-004 (evidence-informed)
Weights sum to exactly 1.0
```

---

## 3. Layer 6 Objective

Transform verified system evidence and existing risk intelligence
into a transparent, deterministic, auditable **Decision Intelligence
Snapshot** that helps a user understand:

- What the current parcel situation indicates
- Which verified factors affect the decision
- Which evidence supports those factors
- Which risks remain unresolved
- What procedural conditions are satisfied or missing
- What decision state the system derives

**This is NOT:**
- Predictive AI
- Autonomous government decision-making
- Legal advice
- A replacement for a human decision-maker
- A second risk calculator

---

## 4. Architecture Boundary

```
INPUTS (existing authoritative data — Layer 6 READS ONLY)
┌─────────────────────────────────────────────────────────┐
│ 1.  Parcel facts (parcels table)                         │
│ 2.  Latest RiskAssessment (risk_assessments table)       │
│ 3.  Risk dimensions + findings (from explanation JSON)   │
│ 4.  Active alerts (alerts table)                         │
│ 5.  DocumentEvidence (document_evidence table)            │
│ 6.  EvidenceQuality (computed from evidence)             │
│ 7.  Evidence provenance (from evidence adapter)          │
│ 8.  Existing statutory_recommendation (parcels table)    │
│ 9.  Procedural/action status (officer_actions table)     │
│ 10. GIS facts (geometry existence, satellite alert)      │
└─────────────────────────────────────────────────────────┘
                          ↓
              DECISION INTELLIGENCE ENGINE
              (computed on-demand, deterministic)
                          ↓
OUTPUT (read-only DecisionIntelligenceSnapshot)
┌─────────────────────────────────────────────────────────┐
│ • decision_state                                         │
│ • decision_summary                                       │
│ • decision_factors (one per dimension + procedural)     │
│ • blocking_conditions                                    │
│ • unresolved_conditions                                  │
│ • supporting_evidence (safe references)                 │
│ • risk_reference (RiskAssessment id + score + level)    │
│ • alert_reference (active alert count + types)          │
│ • evidence_reference (evidence ids + quality)           │
│ • provenance (full traceability)                         │
│ • confidence (data completeness)                        │
│ • methodology_version                                    │
└─────────────────────────────────────────────────────────┘
                          ↓
                    Human Review
                          ↓
              Authorized decision-maker
```

### What Layer 6 DOES

- Aggregates existing authoritative outputs into a decision-ready format
- Classifies factors as BLOCKING / REVIEW / INFORMATIONAL
- Derives a deterministic decision_state from verified inputs
- Preserves full provenance for every factor
- Distinguishes "missing information" from "negative evidence"
- Provides a neutral, evidence-backed summary

### What Layer 6 DOES NOT DO

- Recalculate risk_score or risk_level
- Create alerts
- Modify statutory_recommendation
- Make autonomous acquisition decisions
- Produce legal conclusions
- Use LLM, RAG, embeddings, or external AI
- Use satellite intelligence or blockchain
- Fabricate missing data

---

## 5. Data Flow

```
1. API request: GET /api/v1/parcels/{parcel_id}/decision
   ↓
2. DecisionEngine.assess(parcel_id)
   ↓
3. Load parcel (SELECT * FROM parcels WHERE parcel_id = ?)
   ↓
4. Load latest RiskAssessment (SELECT * FROM risk_assessments
   WHERE parcel_id = ? ORDER BY assessed_at DESC LIMIT 1)
   ↓
5. Load active alerts (SELECT * FROM alerts
   WHERE parcel_id = ? AND acknowledged = false)
   ↓
6. Load latest DocumentEvidence per document
   (SELECT * FROM document_evidence WHERE document_id IN (...)
   ORDER BY document_id ASC, version DESC)
   ↓
7. Compute EvidenceQuality for each (reuse EvidenceQualityService)
   ↓
8. Deserialize RiskAssessment.explanation JSON → RiskAssessmentSnapshot
   ↓
9. Map each risk dimension → DecisionFactor
   ↓
10. Classify each factor: BLOCKING / REVIEW / INFORMATIONAL
   ↓
11. Derive decision_state (deterministic precedence)
   ↓
12. Build DecisionIntelligenceSnapshot
   ↓
13. Return to API caller
```

**No DB writes.** The snapshot is computed on-demand and returned.
The API response is the only output.

---

## 6. Input Contracts

### 6.1 Parcel (existing `parcels` table)

| Field | Type | Layer 6 use |
|---|---|---|
| `id` | Integer PK | FK reference |
| `parcel_id` | String(50) | Business identifier |
| `risk_score` | Integer | NOT used by Layer 6 (uses RiskAssessment instead) |
| `statutory_recommendation` | Text | Passed through verbatim (if present) |
| `officer_action` | String(200) | Procedural status indicator |
| `satellite_change_alert` | Boolean | Geospatial flag |
| `geometry` | Geometry | Existence check only |

### 6.2 Latest RiskAssessment (existing `risk_assessments` table)

| Field | Type | Layer 6 use |
|---|---|---|
| `id` | Integer PK | Referenced in `risk_reference` |
| `risk_score` | Integer | Referenced in `risk_reference` |
| `risk_level` | String(20) | Referenced in `risk_reference` |
| `explanation` | Text (JSON) | Deserialized → `RiskAssessmentSnapshot` |
| `assessed_at` | DateTime | Referenced in `risk_reference` |

### 6.3 RiskAssessmentSnapshot (deserialized from explanation JSON)

| Field | Type | Layer 6 use |
|---|---|---|
| `overall_score` | Integer | Decision factor input |
| `risk_level` | String | Decision state input |
| `confidence` | Float | Decision confidence input |
| `dimensions` | dict[str, DimensionResult] | Per-dimension factor mapping |
| `evidence_provenance` | dict \| None | Evidence eligibility reference |

### 6.4 Active Alerts (existing `alerts` table)

| Field | Type | Layer 6 use |
|---|---|---|
| `id` | Integer PK | Referenced in `alert_reference` |
| `alert_type` | String(50) | Factor classification |
| `severity` | String(20) | Factor classification |
| `acknowledged` | Boolean | Filter: only unacknowledged = "active" |

### 6.5 DocumentEvidence + EvidenceQuality (existing Layer 5)

| Field | Type | Layer 6 use |
|---|---|---|
| `evidence_id` | Integer | Referenced in `evidence_reference` |
| `version` | Integer | Latest version referenced |
| `quality_status` | String | Factor confidence |
| `confidence` | Float | Factor confidence |
| `eligible` | Boolean | Evidence eligibility |

### 6.6 Officer Actions (existing `officer_actions` table)

| Field | Type | Layer 6 use |
|---|---|---|
| `action_type` | String(50) | Procedural readiness |
| `action_date` | DateTime | Staleness check |

---

## 7. Decision Snapshot Contract

### `DecisionIntelligenceSnapshot`

```python
class DecisionIntelligenceSnapshot(BaseModel):
    """The output of the Decision Intelligence Engine.

    Computed on-demand from authoritative upstream data.
    Contains NO risk_score recalculation, NO legal conclusions,
    NO raw OCR/PII. Safe for API responses + audit logs.
    """

    # --- Identity ---
    parcel_id: str                    # Business parcel_id (e.g. "PARC001")
    parcel_internal_id: int           # parcels.id PK
    generated_at: datetime            # UTC timestamp of this computation

    # --- Decision State ---
    decision_state: str               # See §8 for state model
    decision_summary: str             # Neutral, evidence-backed text

    # --- Decision Factors ---
    decision_factors: list[DecisionFactor]  # See §9

    # --- Blocking / Unresolved ---
    blocking_conditions: list[BlockingCondition]
    unresolved_conditions: list[UnresolvedCondition]

    # --- Supporting Evidence ---
    supporting_evidence: list[EvidenceReference]

    # --- Risk Reference ---
    risk_reference: RiskReference | None  # Latest RiskAssessment

    # --- Alert Reference ---
    alert_reference: AlertReference       # Active alert summary

    # --- Evidence Reference ---
    evidence_reference: EvidenceSummary  # Evidence coverage summary

    # --- Provenance ---
    provenance: DecisionProvenance        # Full traceability

    # --- Confidence ---
    data_completeness: float              # 0.0–1.0 (how complete is the data?)
    methodology_version: str              # e.g. "6.1.0"
```

### Supporting types

```python
class DecisionFactor(BaseModel):
    """One factor contributing to the decision state."""
    factor_key: str                    # e.g. "ownership", "litigation"
    factor_label: str                  # e.g. "Ownership / Title"
    classification: str                # "blocking" | "review" | "informational"
    status: str                        # "verified_clear" | "verified_risk" |
                                       # "not_verified" | "insufficient_data"
    risk_score: int | None             # From RiskEngine dimension (if available)
    risk_level: str | None             # From RiskEngine dimension
    findings_count: int                # Number of RiskFindings
    critical_findings: int             # Findings with severity high/critical
    evidence_verified: bool            # Is there eligible evidence?
    evidence_quality: str | None       # "high" | "medium" | "low" | "insufficient" | None
    description: str                   # Neutral explanation
    provenance: FactorProvenance        # Traceability

class BlockingCondition(BaseModel):
    """A condition that blocks decision readiness."""
    condition: str                     # e.g. "pending_litigation"
    source: str                        # "risk_assessment" | "alert" | "procedural"
    detail: str                        # Neutral description
    risk_assessment_id: int | None
    alert_id: int | None

class UnresolvedCondition(BaseModel):
    """A condition that is not blocking but requires attention."""
    condition: str
    source: str
    detail: str
    risk_assessment_id: int | None

class EvidenceReference(BaseModel):
    """Safe reference to supporting evidence."""
    evidence_id: int
    document_id: int
    version: int
    document_type: str
    quality_status: str
    confidence: float
    eligible: bool

class RiskReference(BaseModel):
    """Reference to the latest RiskAssessment used."""
    risk_assessment_id: int
    risk_score: int
    risk_level: str
    confidence: float
    assessed_at: datetime

class AlertReference(BaseModel):
    """Summary of active alerts."""
    active_alert_count: int
    alert_types: list[str]             # e.g. ["risk_litigation", "risk_payment"]
    max_severity: str | None           # "critical" | "high" | "medium" | "low" | None

class EvidenceSummary(BaseModel):
    """Summary of evidence coverage for the parcel."""
    total_documents: int
    documents_with_evidence: int
    documents_with_eligible_evidence: int
    average_confidence: float
    quality_distribution: dict[str, int]  # {high: N, medium: N, low: N, insufficient: N}

class DecisionProvenance(BaseModel):
    """Full provenance for the decision snapshot."""
    risk_assessment_id: int | None
    risk_assessment_assessed_at: datetime | None
    evidence_ids_considered: list[int]
    evidence_versions: dict[int, int]  # {evidence_id: version}
    alert_ids: list[int]
    methodology_version: str
    engine_version: str                # e.g. "decision_engine_v1"

class FactorProvenance(BaseModel):
    """Provenance for a single decision factor."""
    risk_dimension: str | None         # e.g. "ownership"
    risk_findings: list[str]           # rule_ids: ["OWN-001", "OWN-003"]
    evidence_ids: list[int]            # Supporting evidence IDs
    alert_ids: list[int]               # Related alert IDs
```

---

## 8. Decision State Model

### States (deterministic, with explicit precedence)

```
PRECEDENCE (highest first):

1. BLOCKED                    — A verified blocking condition exists
2. INSUFFICIENT_INFORMATION   — Critical data is missing (no risk assessment
                                OR no evidence OR insufficient evidence quality)
3. REVIEW_REQUIRED            — Active risk findings or unacknowledged alerts
                                require human review before proceeding
4. READY_FOR_REVIEW           — All verified conditions are clear; the parcel
                                is ready for human review
```

### State derivation logic (deterministic)

```
IF no RiskAssessment exists:
    → INSUFFICIENT_INFORMATION
    (reason: "No risk assessment has been performed")

ELSE IF any dimension score ≥ 80 (critical risk):
    → BLOCKED
    (reason: "Critical risk in dimension {X}")

ELSE IF any active alert with severity "critical":
    → BLOCKED
    (reason: "Critical active alert: {alert_type}")

ELSE IF any dimension score ≥ 60 (ALERT_THRESHOLD):
    → REVIEW_REQUIRED
    (reason: "High risk in dimension {X}")

ELSE IF any active alert with severity "high":
    → REVIEW_REQUIRED
    (reason: "High-severity active alert: {alert_type}")

ELSE IF no evidence exists for any document:
    → INSUFFICIENT_INFORMATION
    (reason: "No persisted document evidence — cannot verify documents")

ELSE IF all evidence has quality "insufficient":
    → INSUFFICIENT_INFORMATION
    (reason: "All evidence is of insufficient quality")

ELSE IF any dimension has missing_data:
    → REVIEW_REQUIRED
    (reason: "Missing data in dimension {X}: {missing_fields}")

ELSE IF any active alert (any severity):
    → REVIEW_REQUIRED
    (reason: "Active alerts require review")

ELSE:
    → READY_FOR_REVIEW
    (reason: "All verified conditions are clear")
```

### Key design decisions

1. **BLOCKED vs REVIEW_REQUIRED:** A dimension score ≥ 80 (critical)
   is a BLOCKER — the system recommends halting. A score ≥ 60 (high)
   is REVIEW_REQUIRED — a human must review but the system doesn't
   block.

2. **INSUFFICIENT_INFORMATION is NOT BLOCKED:** Missing data is
   different from a verified blocker. The system explicitly says
   "I don't have enough information" rather than "This is blocked."

3. **No evidence ≠ low risk:** Absence of evidence is
   INSUFFICIENT_INFORMATION, not BLOCKED. The system does NOT
   assume the parcel is risky just because evidence is missing.

4. **No "APPROVED" state:** The system never says "approved." The
   best state is READY_FOR_REVIEW — a human still makes the final
   decision.

5. **No legal language:** States use neutral terms. "BLOCKED" means
   "the system identifies a verified condition that should halt
   progress" — NOT "this parcel is legally blocked."

---

## 9. Decision Factor Model

### Factor mapping (one per RiskEngine dimension + procedural + evidence)

| Factor key | Source | Classification logic |
|---|---|---|
| `ownership` | RiskEngine ownership dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `litigation` | RiskEngine litigation dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `encumbrance` | RiskEngine encumbrance dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `mutation` | RiskEngine mutation dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `compensation` | RiskEngine compensation dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `payment` | RiskEngine payment dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `document` | RiskEngine document dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `geospatial` | RiskEngine geospatial dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `procedural` | RiskEngine procedural dimension | score ≥ 80 → blocking; ≥ 60 → review; else informational |
| `evidence_coverage` | Layer 5 evidence + quality | No eligible evidence → insufficient_data |
| `active_alerts` | alerts table (unacknowledged) | critical → blocking; high → review; else informational |

### Factor status values

| Status | Meaning |
|---|---|
| `verified_clear` | RiskEngine dimension evaluated; score < 60; no critical findings |
| `verified_risk` | RiskEngine dimension evaluated; score ≥ 60; findings present |
| `not_verified` | No RiskAssessment exists for this dimension |
| `insufficient_data` | RiskAssessment exists but dimension has missing_data |

### Classification rules (deterministic)

```
IF factor status == "not_verified":
    classification = "review"  (need a risk assessment)
    → contributes to INSUFFICIENT_INFORMATION

ELSE IF factor status == "insufficient_data":
    classification = "review"
    → contributes to REVIEW_REQUIRED

ELSE IF risk_score ≥ 80:
    classification = "blocking"
    → contributes to BLOCKED

ELSE IF risk_score ≥ 60:
    classification = "review"
    → contributes to REVIEW_REQUIRED

ELSE IF critical_findings > 0:
    classification = "review"
    → contributes to REVIEW_REQUIRED

ELSE:
    classification = "informational"
    → does not affect decision_state
```

---

## 10. Blocking / Warning / Informational Model

### Classification hierarchy

```
BLOCKING
  ↓ (if any blocking factor exists)
  decision_state = BLOCKED

REVIEW (WARNING)
  ↓ (if no blocking, but review factors exist)
  decision_state = REVIEW_REQUIRED

INFORMATIONAL
  ↓ (no blocking, no review)
  decision_state = READY_FOR_REVIEW or INSUFFICIENT_INFORMATION
```

### Distinction from Risk severity

| Risk severity | Decision classification | Relationship |
|---|---|---|
| `critical` | `blocking` (if score ≥ 80) | Risk severity is the RiskEngine's assessment; decision classification is Layer 6's interpretation |
| `high` | `review` (if score ≥ 60) | A high-risk finding does NOT automatically block — it requires review |
| `medium` | `informational` (if score < 60) | A medium-risk finding is informational — it does not block or require review |
| `low` | `informational` | Same as medium |
| `info` | `informational` | Same as medium |

**Critical distinction:** `high risk ≠ automatic legal blocker`. A
high-risk finding triggers REVIEW_REQUIRED, not BLOCKED. Only
critical-risk (score ≥ 80) or critical-severity alerts trigger
BLOCKED.

**`low risk ≠ automatic approval`.** Low risk is informational —
it does NOT mean the parcel is ready for acquisition. The
decision_state depends on ALL factors, not just risk level.

---

## 11. Evidence Integration

### How Decision Intelligence consumes Layer 5 evidence

```
1. Load latest DocumentEvidence per document (same query as RiskEngine)
2. Compute EvidenceQuality per evidence (reuse EvidenceQualityService)
3. Check evidence eligibility (reuse ELIGIBLE_QUALITY_STATUSES)
4. Build EvidenceSummary:
   - total_documents
   - documents_with_evidence
   - documents_with_eligible_evidence
   - average_confidence
   - quality_distribution
5. Attach EvidenceReference list to snapshot
```

### Evidence freshness

**NOT CURRENTLY SUPPORTED.** The repository has no freshness model
(no TTL, no "stale after N days" threshold for evidence). The
architecture does NOT invent one.

If freshness is needed in a future step, it would require:
- A new `evidence_freshness_threshold` config value
- A comparison between `extracted_at` and the current time
- A new `freshness_status` field in the quality snapshot

This is explicitly out of scope for Layer 6 Step 1.

### Evidence eligibility for decision factors

Evidence quality affects the `evidence_coverage` factor:

```
IF no evidence exists:
    evidence_coverage.status = "insufficient_data"
    → contributes to INSUFFICIENT_INFORMATION

ELSE IF all evidence has quality "insufficient":
    evidence_coverage.status = "insufficient_data"
    → contributes to INSUFFICIENT_INFORMATION

ELSE IF some evidence has quality "low":
    evidence_coverage.status = "verified_risk" (reduced confidence)
    → contributes to REVIEW_REQUIRED

ELSE (some evidence has quality "high" or "medium"):
    evidence_coverage.status = "verified_clear"
    → informational (does not affect decision_state)
```

---

## 12. RiskEngine Integration

### Integration boundary

The Decision Intelligence Engine CONSUMES the latest
`RiskAssessment` row. It does NOT call `RiskEngine.assess()` directly.

**Rationale:** The latest `RiskAssessment` is the authoritative,
persisted, audited risk output. Calling `RiskEngine.assess()` again
would:
- Duplicate the calculation
- Potentially produce a different score if data changed since the
  last assessment
- Bypass the audit trail

### Flow

```
1. SELECT latest RiskAssessment WHERE parcel_id = ? ORDER BY assessed_at DESC LIMIT 1
2. Deserialize explanation JSON → RiskAssessmentSnapshot
3. For each dimension in snapshot.dimensions:
   → Create DecisionFactor
4. Use snapshot.evidence_provenance (if present) for evidence reference
5. Use snapshot.overall_score + risk_level for risk_reference
```

### If no RiskAssessment exists

```
decision_state = INSUFFICIENT_INFORMATION
decision_summary = "No risk assessment has been performed for this parcel.
                     Run a risk assessment to generate a decision intelligence
                     snapshot."
all factor statuses = "not_verified"
```

The system does NOT fabricate risk data. It explicitly reports that
a risk assessment is needed.

---

## 13. Alert Integration

### Alert consumption

```
1. SELECT active alerts WHERE parcel_id = ? AND acknowledged = false
2. Count by severity
3. If any severity = "critical" → blocking
4. If any severity = "high" → review
5. Else → informational
6. Attach alert_ids to provenance
```

### Alert types consumed

The existing `_DIMENSION_ALERT_TYPE` map produces alert types like:
`risk_ownership`, `risk_litigation`, `risk_encumbrance`, etc.

The Decision layer maps these back to their corresponding decision
factors. For example, `risk_litigation` alert → `litigation` factor.

### No alert creation

Layer 6 NEVER creates alerts. It only READS existing alerts.

---

## 14. Provenance Model

### Full traceability chain

```
DecisionIntelligenceSnapshot
    ↓
    risk_reference.risk_assessment_id
        ↓
        RiskAssessment.explanation (JSON)
            ↓
            RiskAssessmentSnapshot.dimensions
                ↓
                DimensionResult.findings
                    ↓
                    RiskFinding.rule_id + evidence
                        ↓
                        evidence_provenance (from Step 7 adapter)
                            ↓
                            EvidenceProvenanceRecord.evidence_id + version
                                ↓
                                DocumentEvidence (persisted)
                                    ↓
                                    Document (source)
```

### Provenance fields (all safe — no raw values)

| Field | Source |
|---|---|
| `risk_assessment_id` | Latest RiskAssessment PK |
| `risk_assessment_assessed_at` | RiskAssessment.assessed_at |
| `evidence_ids_considered` | List of DocumentEvidence IDs |
| `evidence_versions` | {evidence_id: version} map |
| `alert_ids` | List of active Alert IDs |
| `methodology_version` | Constant (e.g. "6.1.0") |
| `engine_version` | Constant (e.g. "decision_engine_v1") |

### Per-factor provenance

| Field | Source |
|---|---|
| `risk_dimension` | The RiskEngine dimension key |
| `risk_findings` | List of rule_ids from that dimension |
| `evidence_ids` | Evidence IDs that contributed to the dimension |
| `alert_ids` | Alert IDs related to this dimension |

---

## 15. Privacy Model

### What is NEVER exposed

- Aadhaar numbers
- PAN numbers
- Government ID values
- Raw OCR text
- Source text snippets
- Field values from extracted fields
- Owner personal details (phone, email, address)

### What IS exposed (safe references)

- Evidence IDs + versions (numeric references)
- Document IDs + types (metadata)
- Quality statuses (high/medium/low/insufficient)
- Confidence values (0.0–1.0 floats)
- RiskAssessment IDs + scores (numeric)
- Alert IDs + types + severities (metadata)
- Boolean presence flags (e.g. `evidence_government_id_verified: true`)
- Factor statuses (verified_clear/verified_risk/not_verified/insufficient_data)

### Defense-in-depth

Even though upstream layers already filter sensitive data, the
Decision layer will:
- Never read `owners.aadhaar_number` or `owners.pan_number`
- Never read `document_evidence.extracted_text`
- Never read `document_evidence.fields` (raw field values)
- Only read safe metadata (IDs, versions, quality, confidence)

---

## 16. Human Review Boundary

```
ECLIPSE NEXUS SYSTEM
        ↓
Decision Intelligence Engine (deterministic, computed on-demand)
        ↓
DecisionIntelligenceSnapshot
    • decision_state (READY_FOR_REVIEW / REVIEW_REQUIRED / BLOCKED / INSUFFICIENT_INFORMATION)
    • decision_factors (with classification + provenance)
    • decision_summary (neutral, evidence-backed text)
        ↓
Human Review (authorized officer)
    • Reads the snapshot
    • Evaluates the factors
    • Considers external context not in the system
    • Makes the final decision
        ↓
Authorized Decision-Maker
    • Approves, rejects, or defers
    • Records the decision in the existing officer_actions table
```

### Forbidden statements

The system MUST NEVER produce:
- "Government should acquire this land."
- "Acquisition is legally approved."
- "This parcel is safe for acquisition."
- "This parcel is legally invalid."

### Allowed statements

The system MAY produce:
- "Review required because: litigation risk score is 70 (threshold: 60)."
- "Information incomplete because: no persisted document evidence."
- "Verified conditions currently indicate: ownership is clear, no active alerts."
- "Blocking condition: critical risk in encumbrance dimension (score: 85)."

---

## 17. API Design

### Future endpoint (NOT implemented in Step 1)

```
GET /api/v1/parcels/{parcel_id}/decision
```

### Request

| Parameter | Type | Description |
|---|---|---|
| `parcel_id` | String (path) | Business parcel_id (e.g. "PARC001") |

No query parameters. No request body. The snapshot is computed
on-demand from existing data.

### Response (200 OK)

```json
{
  "parcel_id": "PARC001",
  "parcel_internal_id": 1,
  "generated_at": "2026-09-18T19:00:00Z",
  "decision_state": "REVIEW_REQUIRED",
  "decision_summary": "Review required because: litigation risk score is 70...",
  "decision_factors": [...],
  "blocking_conditions": [],
  "unresolved_conditions": [...],
  "supporting_evidence": [...],
  "risk_reference": {
    "risk_assessment_id": 56,
    "risk_score": 42,
    "risk_level": "medium",
    "confidence": 0.92,
    "assessed_at": "2026-09-18T18:00:00Z"
  },
  "alert_reference": {
    "active_alert_count": 1,
    "alert_types": ["risk_litigation"],
    "max_severity": "high"
  },
  "evidence_reference": {
    "total_documents": 2,
    "documents_with_evidence": 1,
    "documents_with_eligible_evidence": 1,
    "average_confidence": 0.95,
    "quality_distribution": {"high": 1, "medium": 0, "low": 0, "insufficient": 0}
  },
  "provenance": {
    "risk_assessment_id": 56,
    "risk_assessment_assessed_at": "2026-09-18T18:00:00Z",
    "evidence_ids_considered": [42],
    "evidence_versions": {"42": 1},
    "alert_ids": [12],
    "methodology_version": "6.1.0",
    "engine_version": "decision_engine_v1"
  },
  "data_completeness": 0.85,
  "methodology_version": "6.1.0"
}
```

### Error conditions

| HTTP status | Condition |
|---|---|
| 404 | Parcel not found |
| 200 (with state=INSUFFICIENT_INFORMATION) | No RiskAssessment exists |
| 200 (with state=INSUFFICIENT_INFORMATION) | No evidence exists |
| 500 | Internal error (should never happen with well-formed data) |

### Relationship to existing endpoints

- Does NOT replace `GET /parcels/{id}/risk/latest` — that returns
  the raw RiskAssessment.
- Does NOT replace `GET /parcels/{id}/evidence` — that returns the
  evidence list.
- The decision endpoint is a READ-ONLY AGGREGATION of both + alerts +
  procedural status.

---

## 18. Database Strategy

### Option A: Computed on-demand (RECOMMENDED for Step 2)

```
GET /parcels/{id}/decision
  → DecisionEngine.assess(parcel_id)
    → SELECT parcel, latest RiskAssessment, active alerts, latest evidence
    → Compute quality
    → Map factors
    → Derive state
    → Return snapshot
  → No DB writes
```

**Pros:**
- Zero migrations
- Always reflects the latest data
- No stale decisions
- Simple auditability (provenance points to existing rows)
- Matches the existing RiskEngine pattern (computed on-demand)

**Cons:**
- Recomputes on every request
- No historical decision snapshots (but provenance references
  historical RiskAssessment + evidence versions)

### Option B: Persisted decision snapshot (FUTURE — not Step 2)

Would require:
- A new `decision_snapshots` table
- A migration
- A POST endpoint to trigger computation + persistence
- Historical decision tracking

**Pros:**
- Historical decisions preserved
- Faster reads (no recomputation)

**Cons:**
- Schema change
- Staleness risk
- More complex audit trail

### Option C: Hybrid (FUTURE — not Step 2)

Computed on-demand, but cached in memory or Redis with a short TTL.

### Decision for Step 2

**Option A (computed on-demand).** Matches the existing architecture
pattern. Zero migrations. The RiskEngine itself is computed on-demand
(`POST /risk/assess` triggers computation + persistence; `GET /risk/latest`
reads the persisted result). The Decision layer can follow the same
pattern in a future step if persistence is needed.

---

## 19. Audit Strategy

### Auditability without persistence

The DecisionIntelligenceSnapshot is fully auditable via its
`provenance` field:

```
Decision
  → risk_assessment_id (which RiskAssessment was used)
    → RiskAssessment.explanation (JSON with all findings)
      → Each finding has rule_id + evidence
        → evidence_provenance (from Step 7 adapter)
          → evidence_id + version
            → DocumentEvidence (persisted, immutable)
```

An auditor can:
1. Read the DecisionIntelligenceSnapshot's `provenance`
2. Look up the `risk_assessment_id` in `risk_assessments`
3. Deserialize the `explanation` JSON
4. Trace each finding's `evidence_provenance` to the specific
   `DocumentEvidence` row + version
5. Verify the evidence quality + eligibility

### Existing AuditLog usage

If the future implementation persists decisions (Option B), each
decision snapshot would get an `AuditLog` entry with:
- `entity_type = "decision_snapshot"`
- `entity_id = <snapshot_id>`
- `action = "create"`
- `changes` = JSON with safe metadata (decision_state,
  risk_assessment_id, evidence_ids, alert_ids — NO raw values)

For Step 2 (computed on-demand, no persistence), no AuditLog entry
is needed — the snapshot is ephemeral and reproducible.

---

## 20. Failure Modes

| Scenario | Behavior |
|---|---|
| Parcel not found | 404 response |
| No RiskAssessment exists | 200 with `decision_state = INSUFFICIENT_INFORMATION`, all factors `not_verified` |
| No evidence exists | 200 with `evidence_reference.documents_with_evidence = 0`, `evidence_coverage` factor = `insufficient_data` |
| Low-quality evidence only | 200 with `evidence_coverage` factor = `verified_risk` (reduced confidence) |
| Insufficient evidence only | 200 with `evidence_coverage` factor = `insufficient_data` → contributes to `INSUFFICIENT_INFORMATION` |
| Conflicting signals (e.g. low risk but critical alert) | State = `BLOCKED` (alerts override risk score) |
| Multiple active alerts | All counted; max severity determines classification |
| Missing procedural data | `procedural` factor = `not_verified` or `insufficient_data` |
| Malformed RiskAssessment explanation JSON | 500 error (should never happen — Layer 4 produces valid JSON) |
| Deleted/cascaded evidence | Evidence reference shows 0 documents with evidence; no orphan references |
| Historical evidence versions | Only latest version is referenced (matches Step 7 adapter behavior) |
| Stale risk assessment | NOT CURRENTLY SUPPORTED — no staleness detection. The latest RiskAssessment is always used regardless of age. |
| Parcel with no documents | `evidence_coverage` factor = `insufficient_data` |

---

## 21. Performance Strategy

### Query strategy (3 queries + in-memory computation)

```
Query 1: SELECT * FROM parcels WHERE parcel_id = ?           (1 row)
Query 2: SELECT * FROM risk_assessments
         WHERE parcel_id = ? ORDER BY assessed_at DESC LIMIT 1  (1 row)
Query 3: SELECT * FROM alerts
         WHERE parcel_id = ? AND acknowledged = false          (N rows)
```

Plus evidence loading (reuses Step 7's pattern):
```
Query 4: SELECT de.* FROM document_evidence de
         WHERE de.document_id IN (SELECT id FROM documents WHERE parcel_id = ?)
         ORDER BY de.document_id ASC, de.version DESC           (N rows)
```

Total: 4 queries. No N+1.

### Reuse strategy

- **Reuse latest RiskAssessment** — do NOT call `RiskEngine.assess()`
- **Reuse EvidenceQualityService** — do NOT recompute quality
- **Reuse existing alert query** — same as RiskEngine's `_collect_facts`
- **No duplicate OCR** — evidence is already persisted
- **No duplicate RiskEngine calculation** — RiskAssessment is already computed

### No polling

The decision endpoint is request/response. No background loops.

---

## 22. Security / Trust Boundaries

```
┌──────────────────────────────────────────────────┐
│ DATABASE (authoritative source)                   │
│ - parcels, risk_assessments, alerts,              │
│   document_evidence, officer_actions              │
└──────────────────┬───────────────────────────────┘
                   │ READ ONLY
┌──────────────────▼───────────────────────────────┐
│ RISKENGINE (Layer 4 — LOCKED)                    │
│ - Computes risk_score, risk_level, findings        │
│ - Persists to risk_assessments                    │
│ - Generates alerts                                │
└──────────────────┬───────────────────────────────┘
                   │ READ ONLY (latest RiskAssessment)
┌──────────────────▼───────────────────────────────┐
│ EVIDENCE ADAPTER (Layer 5 — LOCKED)               │
│ - Quality-gates evidence                          │
│ - Produces safe boolean facts + provenance         │
│ - Feeds into RiskEngine (DOC-004)                  │
└──────────────────┬───────────────────────────────┘
                   │ READ ONLY (evidence + quality)
┌──────────────────▼───────────────────────────────┐
│ DECISION INTELLIGENCE ENGINE (Layer 6 — NEW)      │
│ - Reads latest RiskAssessment                     │
│ - Reads active alerts                             │
│ - Reads latest evidence + quality                  │
│ - Computes decision_state + factors               │
│ - NO DB writes                                    │
└──────────────────┬───────────────────────────────┘
                   │ READ ONLY (snapshot)
┌──────────────────▼───────────────────────────────┐
│ API (GET /parcels/{id}/decision)                  │
│ - Returns DecisionIntelligenceSnapshot            │
│ - No auth changes (existing FastAPI patterns)      │
└──────────────────┬───────────────────────────────┘
                   │ HTTPS
┌──────────────────▼───────────────────────────────┐
│ FRONTEND (future — not Step 1)                    │
│ - Renders decision state + factors                 │
│ - Read-only display                               │
└──────────────────────────────────────────────────┘
```

### Trust boundary rules

1. **Database → Decision Engine:** READ ONLY. No writes.
2. **RiskEngine → Decision Engine:** The Decision Engine reads the
   latest `RiskAssessment` row. It does NOT call `RiskEngine.assess()`.
3. **Evidence → Decision Engine:** The Decision Engine reads
   `DocumentEvidence` + computes `EvidenceQuality`. It does NOT
   re-run OCR or extraction.
4. **Decision Engine → API:** The snapshot is returned as-is. No
   transformation.
5. **API → Frontend:** The frontend renders the snapshot. No
   recalculation.

---

## 23. Testing Strategy

### Unit tests (Step 2)

| Test group | Description |
|---|---|
| State precedence | BLOCKED > INSUFFICIENT > REVIEW > READY |
| Factor mapping | Each RiskEngine dimension → correct DecisionFactor |
| Blocker classification | score ≥ 80 → blocking; ≥ 60 → review; < 60 → informational |
| Missing data | dimension.missing_data → insufficient_data status |
| Evidence eligibility | high/medium → eligible; low/insufficient → excluded |
| Deterministic output | Same input → same output |
| No evidence | INSUFFICIENT_INFORMATION, no fabricated facts |
| No risk assessment | INSUFFICIENT_INFORMATION, all not_verified |
| Alert classification | critical → blocking; high → review; medium/low → informational |
| Provenance | All factors traceable to source |
| Privacy | No raw OCR / PII in snapshot |

### Integration tests (Step 2-3)

| Test group | Description |
|---|---|
| RiskAssessment → Decision | Latest RiskAssessment consumed correctly |
| Evidence → Decision | Evidence quality + eligibility reflected |
| Alerts → Decision | Active alerts classified correctly |
| Provenance chain | Decision → RiskAssessment → Findings → Evidence |
| Privacy | No sensitive patterns in any response |

### API tests (Step 2-3)

| Test group | Description |
|---|---|
| Response schema | All required fields present |
| Parcel not found | 404 |
| No risk assessment | 200 with INSUFFICIENT_INFORMATION |
| Deterministic response | Same input → same response |

### Frontend tests (Step 3-4)

| Test group | Description |
|---|---|
| Decision state rendering | 4 states displayed correctly |
| Factor list | All factors with classification badges |
| Blocking conditions | Clearly displayed |
| Evidence references | Safe references shown |
| Empty/error states | Graceful handling |
| Accessibility | Not color-only, keyboard accessible |

### E2E (Step 4)

```
Document → Evidence → Quality → Risk → Decision → UI
```

---

## 24. Layer 4 Protection

### Components that MUST NOT change

| Component | Protection level |
|---|---|
| 9 risk dimensions | UNCHANGED |
| 32 existing rules + DOC-004 | UNCHANGED |
| Risk weights | UNCHANGED |
| RiskEngine calculation | UNCHANGED |
| `parcels.risk_score` | UNCHANGED (only RiskEngine syncs it) |
| `ALERT_THRESHOLD = 60` | UNCHANGED |
| Alert generation | UNCHANGED |
| Alert lifecycle | UNCHANGED |
| Audit behavior | UNCHANGED |

### How Layer 6 consumes Layer 4

- Reads the latest `RiskAssessment` row (SELECT)
- Deserializes `explanation` JSON → `RiskAssessmentSnapshot`
- Maps each dimension to a `DecisionFactor`
- References `risk_assessment_id` in provenance

Layer 6 NEVER calls `RiskEngine.assess()`. It uses the persisted
output.

---

## 25. Layer 5 Protection

### Components that MUST NOT change

| Component | Protection level |
|---|---|
| OCR provider architecture | UNCHANGED |
| Extraction logic | UNCHANGED |
| Validation logic | UNCHANGED |
| `DocumentEvidence` table + versioning | UNCHANGED |
| `EvidenceQuality` calculation | UNCHANGED |
| Evidence Adapter | UNCHANGED |
| Evidence provenance | UNCHANGED |
| Privacy controls (maskSensitive, boolean flags) | UNCHANGED |
| Evidence UI (Step 4/6) | UNCHANGED |

### How Layer 6 consumes Layer 5

- Reads latest `DocumentEvidence` per document (SELECT)
- Computes `EvidenceQuality` via existing `EvidenceQualityService`
- Reads `evidence_provenance` from the `RiskAssessmentSnapshot`
  (if the latest assessment was evidence-informed)
- References `evidence_id` + `version` in provenance

Layer 6 NEVER re-runs OCR, extraction, or quality calculation beyond
what `EvidenceQualityService` already does.

---

## 26. Step 2 Implementation Plan

### Scope

Implement the `DecisionEngine` + `GET /parcels/{id}/decision` endpoint.

### Files to create

| Path | Purpose |
|---|---|
| `backend/app/decision/__init__.py` | Package init |
| `backend/app/decision/models.py` | Pydantic models (DecisionIntelligenceSnapshot + supporting types) |
| `backend/app/decision/engine.py` | DecisionEngine — the computation logic |
| `backend/app/decision/config.py` | Constants (BLOCKING_THRESHOLD, REVIEW_THRESHOLD, methodology_version) |
| `backend/app/api/v1/endpoints/decision.py` | API endpoint |
| `backend/tests/test_layer6_step2_decision.py` | Unit + integration tests |

### Files to modify

| Path | Change |
|---|---|
| `backend/app/api/v1/api.py` | Register decision router |

### No migrations. No frontend changes. No new tables.

---

## 27. Step 3 Implementation Plan

### Scope

Add frontend Decision Intelligence panel to the parcel detail view.

### Files to create

| Path | Purpose |
|---|---|
| `frontend/src/hooks/useDecision.ts` | `useDecision(parcelId)` hook |
| `frontend/src/components/panels/sections/DecisionIntelligenceSection.tsx` | Decision panel |
| `frontend/src/types/api.ts` | Add Decision types |
| `frontend/src/lib/__tests__/layer6-decision.test.ts` | Frontend tests |

### Files to modify

| Path | Change |
|---|---|
| `frontend/src/components/panels/ParcelDetailPanel.tsx` | Add DecisionIntelligenceSection |

### No backend changes. No migrations.

---

## 28. Step 4 E2E + Lock Plan

### Scope

End-to-end verification + final QA + Layer 6 lock.

### Tasks

1. Run full backend regression (645+ tests)
2. Run full frontend regression (158+ tests)
3. Run real PostgreSQL E2E: document → evidence → quality → risk → decision → UI
4. Privacy audit
5. Determinism test
6. Version-change test
7. No-evidence test
8. Browser verification (if available)
9. Generate `docs/LAYER6_FINAL_INTEGRATION_QA_REPORT.md`
10. Lock Layer 6

---

## 29. Known Limitations

1. **No persistence.** The Decision Intelligence Snapshot is computed
   on-demand. Historical decision snapshots are NOT stored. A future
   step can add a `decision_snapshots` table if needed.

2. **No staleness detection.** The system uses the latest
   RiskAssessment regardless of age. There is no "risk assessment
   is stale" check. A future step can add a staleness threshold.

3. **No evidence freshness.** The system has no concept of "evidence
   is stale." Evidence quality does not degrade over time. A future
   step can add freshness rules.

4. **Limited evidence-to-factor mapping.** The `evidence_coverage`
   factor is the only evidence-derived decision factor. Individual
   dimensions (ownership, litigation, etc.) do NOT directly consume
   evidence facts — they consume the RiskEngine's dimension scores,
   which already incorporate evidence via DOC-004. A future step can
   add per-dimension evidence integration.

5. **No conflict resolution.** If risk score and alerts disagree
   (e.g. low risk but critical alert), the system reports the most
   severe state (BLOCKED). It does NOT attempt to reconcile the
   conflict — that is the human reviewer's job.

6. **No legal language.** The system never says "legally valid" or
   "legally blocked." It uses neutral terms. Legal conclusions are
   the human decision-maker's responsibility.

7. **No RAG / LLM / AI.** The Decision Engine is purely deterministic.
   No embeddings, no vector search, no LLM reasoning.

8. **No satellite intelligence.** Out of scope.

9. **No blockchain.** Out of scope.

10. **No notification delivery.** Out of scope.

11. **No autonomous decisions.** The system never makes a decision.
    It produces a snapshot for human review.

12. **No new risk dimensions.** The 9 existing RiskEngine dimensions
    are the only source of risk. Layer 6 does NOT add new dimensions.

---

## 30. Final Architecture Decision

### Summary

Layer 6 Decision Intelligence is a **computed-on-demand, read-only
aggregation layer** that consumes the latest RiskAssessment, active
alerts, and evidence quality to produce a deterministic
DecisionIntelligenceSnapshot with:

- 4 decision states (BLOCKED / INSUFFICIENT_INFORMATION / REVIEW_REQUIRED / READY_FOR_REVIEW)
- Per-dimension decision factors with classification (blocking / review / informational)
- Full provenance (RiskAssessment ID, evidence IDs + versions, alert IDs)
- Safe references (no raw OCR, no Aadhaar/PAN, no field values)
- Neutral, evidence-backed summary text

### Architecture quality bar

| Criterion | Status |
|---|---|
| Based on actual repository inspection | ✅ |
| Compatible with Layer 4 | ✅ |
| Compatible with Layer 5 | ✅ |
| RiskEngine remains authoritative | ✅ |
| No duplicate risk calculation | ✅ |
| No unsupported inference | ✅ |
| Deterministic | ✅ |
| Explainable | ✅ |
| Auditable | ✅ |
| Privacy-safe | ✅ |
| Human-review boundary preserved | ✅ |
| No unnecessary schema changes | ✅ |
| No premature implementation | ✅ |
| Future API contract is clear | ✅ |
| Future frontend contract is clear | ✅ |
| Edge cases are defined | ✅ |
| Test strategy is complete | ✅ |

### LAYER 6 STEP 1 STATUS: ✅ PASS

---

**STOP. DO NOT IMPLEMENT LAYER 6 STEP 2.**
