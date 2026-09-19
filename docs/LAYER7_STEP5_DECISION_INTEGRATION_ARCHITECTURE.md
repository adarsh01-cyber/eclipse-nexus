# ECLIPSE NEXUS — LAYER 7 / STEP 5
## CONTEXTUAL INTELLIGENCE → DECISION INTELLIGENCE
## INTEGRATION ARCHITECTURE + SAFE IMPLEMENTATION PLAN

---

## 1. Executive Summary

This document designs a SAFE integration between Layer 7 Contextual
Intelligence and Layer 6 Decision Intelligence. The integration allows
contextual intelligence signals (flood zones, seismic zones, infrastructure
proximity, etc.) to surface as **contextual factors** inside the
DecisionIntelligenceSnapshot — WITHOUT modifying RiskEngine scores,
DecisionEngine state logic, or any existing authority boundary.

**Recommended architecture: Option A (Presentation Link) + Option C
(Contextual Factors as Informational).**

The smallest safe change: the DecisionEngine gains an optional
`contextual_intelligence` reference on the snapshot — a read-only
summary of Layer 7 signals with full provenance. Contextual signals
appear as `informational` classification factors with `verified_clear`
status. They NEVER modify `decision_state`, `risk_score`, `risk_level`,
alerts, or blocking conditions.

**Zero migrations. Zero risk-score changes. Zero decision-state changes.
Full backwards compatibility. Full provenance. Full privacy.**

---

## 2. Existing Layer 6 Architecture

### DecisionEngine (`backend/app/decision/engine.py`)

**Inputs (read-only):**
1. Parcel (parcels table)
2. Latest RiskAssessment (ORDER BY assessed_at DESC LIMIT 1)
3. Active alerts (WHERE acknowledged = false)
4. Latest DocumentEvidence per document + EvidenceQuality
5. Officer actions

**Decision-state logic (deterministic precedence):**
1. BLOCKED — dimension score ≥ 80 OR critical alert
2. INSUFFICIENT_INFORMATION — no RiskAssessment OR no eligible evidence
3. REVIEW_REQUIRED — dimension score ≥ 60 OR high alert OR missing data
4. READY_FOR_REVIEW — all clear

**Factor model (11 factors):**
- 9 RiskEngine dimensions (ownership, litigation, etc.)
- evidence_coverage
- active_alerts

Each factor: `factor_key`, `factor_label`, `classification`
(blocking/review/informational), `status`
(verified_clear/verified_risk/not_verified/insufficient_data),
`risk_score`, `findings_count`, `critical_findings`, `missing_data`,
`evidence_verified`, `evidence_quality`, `description`, `provenance`.

**Blocking/unresolved conditions:** derived from factors with
blocking/review classification + critical alerts.

**Data completeness:** 5 binary checks × 0.2 each
(RA exists, has documents, has evidence, has eligible evidence, has
officer actions).

**Provenance:** risk_assessment_id, evidence_ids, evidence_versions,
alert_ids, methodology_version, engine_version.

### DecisionIntelligenceSnapshot (Pydantic model)

Fields: parcel_id, generated_at, decision_state, decision_summary,
decision_factors[], blocking_conditions[], unresolved_conditions[],
supporting_evidence[], risk_reference, alert_reference,
evidence_reference, provenance, data_completeness, methodology_version.

---

## 3. Existing Layer 7 Architecture

### IntelligenceEngine (`backend/app/intelligence_layer/engine.py`)

**Inputs (read-only):**
1. Parcel + geometry WKT (from PostGIS)
2. 3 fixture providers (hazard, environment, infrastructure)

**Output:** IntelligenceSnapshot with:
- signals[] (normalized, spatially-matched, quality-assessed)
- sources[] (provider metadata)
- summary (total_signals, by_category, by_severity)
- provenance (methodology_version, engine_version, sources_consulted,
  normalization_version)

### IntelligenceSignal

Fields: signal_id, parcel_id, source_id, signal_type, title, description,
value, unit, severity (info/advisory/caution), status, timestamps,
spatial_relation, distance_meters, source_reference, provenance, quality.

### IntelligenceQuality

Fields: source_available, spatial_confidence, temporal_freshness
(CURRENT/RECENT/STALE/UNKNOWN), data_completeness, provider_reliability.

### Key properties

- Computed on-demand (no persistence)
- Uses PostGIS `ST_Distance(geography)` for geodesic distance
- Graceful provider failure (no data ≠ safe)
- SYNTHETIC fixture labeling
- No PII exposure

---

## 4. Authority Boundaries

```
Layer 4 RiskEngine     → LOCKED — risk_score, risk_level, alerts
Layer 5 Evidence       → LOCKED — DocumentEvidence, EvidenceQuality
Layer 6 DecisionEngine → LOCKED — decision_state, decision factors
Layer 7 Intelligence   → LOCKED — contextual signals, quality, provenance
```

**Integration rule:** Layer 7 may be CONSUMED by Layer 6 as a
read-only contextual input. Layer 7 MUST NOT become authoritative for
any decision state, risk score, or alert.

---

## 5. Integration Options

### OPTION A: Presentation Link Only

Layer 6 and Layer 7 remain completely separate. The frontend fetches
both `/decision` and `/intelligence` independently and displays them
side by side.

| Criterion | Assessment |
|---|---|
| Architectural impact | ZERO — no code changes |
| Safety | MAXIMUM — no coupling |
| Complexity | LOWEST |
| Test burden | ZERO new tests |
| Backwards compatibility | FULL |
| Privacy impact | NONE |
| Provenance impact | NONE |
| DB schema changes | NONE |
| **Value to reviewer** | LOW — no integrated context in decision snapshot |

### OPTION B: Layer 6 Consumes Layer 7 as Read-Only Input

Layer 7 signals become additional DecisionFactors that can modify
classification (e.g. a `caution` signal → `review` classification).

| Criterion | Assessment |
|---|---|
| Architectural impact | MODERATE — DecisionEngine imports IntelligenceEngine |
| Safety | CONCERN — contextual signals could influence decision_state |
| Complexity | MODERATE |
| Test burden | HIGH — must prove no state change |
| Backwards compatibility | RISK — adding signals could change existing decisions |
| Privacy impact | LOW |
| Provenance impact | MODERATE — intelligence provenance enters decision |
| DB schema changes | NONE |
| **Value to reviewer** | HIGH — but safety risk too high for MVP |

### OPTION C: Contextual Factors as Informational (RECOMMENDED)

Layer 7 signals appear as `informational` factors in the
DecisionIntelligenceSnapshot. They carry full provenance + quality
but have `classification = "informational"` and
`status = "verified_clear"` — they NEVER affect decision_state,
blocking_conditions, or unresolved_conditions.

The DecisionEngine gains an optional `contextual_intelligence` summary
on the snapshot. If Layer 7 is unavailable, the snapshot is identical
to the current behavior (field = None).

| Criterion | Assessment |
|---|---|
| Architectural impact | SMALL — DecisionEngine optionally loads IntelligenceSnapshot |
| Safety | HIGH — informational factors cannot change state |
| Complexity | LOW |
| Test burden | MODERATE — prove no state change |
| Backwards compatibility | FULL — field is optional, defaults to None |
| Privacy impact | NONE — only safe metadata transferred |
| Provenance impact | LOW — contextual provenance attached |
| DB schema changes | NONE |
| **Value to reviewer** | MODERATE — reviewer sees contextual factors in decision snapshot |

---

## 6. Recommended Architecture

**Option C: Contextual Factors as Informational.**

### Implementation approach

1. The DecisionEngine gains a new optional step: after building the
   existing 11 factors, it optionally loads the IntelligenceSnapshot
   (if Layer 7 is available) and converts each signal into an
   `informational` DecisionFactor.

2. A new `contextual_intelligence` field is added to
   `DecisionIntelligenceSnapshot` — an optional summary of the
   intelligence signals considered.

3. The `decision_state` derivation is UNCHANGED. Contextual factors
   have `classification = "informational"` and do NOT participate in
   the BLOCKED / REVIEW_REQUIRED / INSUFFICIENT_INFORMATION logic.

4. The `data_completeness` formula gains a 6th binary check (0.2
   each, rebalanced to ~0.167 each): "Layer 7 intelligence available?"

5. The `decision_summary` may include a contextual note when
   intelligence signals are present (e.g. "Contextual intelligence:
   3 signals (1 advisory, 2 informational).").

### Why NOT Option B

Option B allows contextual signals to influence decision_state.
This violates the authority boundary — a synthetic flood-zone fixture
should NOT be able to change a parcel from READY_FOR_REVIEW to
REVIEW_REQUIRED. That authority belongs to the RiskEngine.

Option C provides the reviewer with contextual information inside the
decision snapshot WITHOUT granting Layer 7 any authority over the
decision state.

### Why NOT Option A alone

Option A provides zero integration value. The reviewer would need to
look at two separate panels and mentally correlate them. Option C
brings the context INTO the decision snapshot while keeping it
non-authoritative.

---

## 7. Contextual Factor Model

### New DecisionFactor entries (from Layer 7 signals)

Each IntelligenceSignal becomes a DecisionFactor:

```python
DecisionFactor(
    factor_key=f"contextual_{signal.signal_type}",
    factor_label=signal.title,
    classification="informational",     # NEVER blocking or review
    status="verified_clear",            # Contextual, not risk
    risk_score=None,                    # NO risk score
    risk_level=None,                    # NO risk level
    findings_count=0,                   # NO risk findings
    critical_findings=0,                # NO critical findings
    missing_data=[],                    # NO missing risk data
    evidence_verified=False,             # Not evidence — intelligence
    evidence_quality=None,              # Not evidence quality
    description=signal.description,
    provenance=FactorProvenance(
        risk_dimension=None,            # NOT a risk dimension
        risk_findings=[],               # NO risk rule IDs
        evidence_ids=[],                # NO evidence IDs
        alert_ids=[],                   # NO alert IDs
    ),
)
```

### New snapshot field: `contextual_intelligence`

```python
class ContextualIntelligenceReference(BaseModel):
    """Optional Layer 7 intelligence summary on the decision snapshot."""
    available: bool                     # Was Layer 7 reachable?
    signal_count: int                   # How many signals?
    by_category: dict[str, int]         # HAZARD: N, ENVIRONMENT: N, ...
    by_severity: dict[str, int]         # info: N, advisory: N, caution: N
    signals: list[ContextualSignalRef]  # Safe references only
    methodology_version: str
    engine_version: str
```

```python
class ContextualSignalRef(BaseModel):
    """Safe reference to a contextual intelligence signal."""
    signal_id: str
    signal_type: str
    title: str
    severity: str                       # info / advisory / caution
    spatial_relation: str | None
    distance_meters: float | None
    freshness: str                      # CURRENT / RECENT / STALE / UNKNOWN
    source_id: str
    provider: str
    is_synthetic: bool                  # True for fixture-based
```

### CRITICAL: What contextual factors do NOT carry

- `risk_score` → always None
- `risk_level` → always None
- `findings_count` → always 0
- `critical_findings` → always 0
- `missing_data` → always []
- Risk rule IDs → always []
- Evidence IDs → always []
- Alert IDs → always []
- Raw payloads → never

---

## 8. Freshness Handling

Layer 7 freshness states (CURRENT/RECENT/STALE/UNKNOWN) are preserved
in the `ContextualSignalRef.freshness` field.

**Rule:** Stale contextual data does NOT become a blocking condition.
Stale data is informational — the reviewer sees it is stale and can
decide whether to seek fresh data.

---

## 9. Quality Handling

Layer 7 IntelligenceQuality is NOT merged with Layer 5 EvidenceQuality.

The `ContextualSignalRef` carries only the `freshness` field (the most
human-relevant quality dimension). The full IntelligenceQuality is
available via the separate `/intelligence` endpoint.

**Rule:** A contextual signal with low quality is visibly distinguished
from a high-quality signal via the `freshness` field and the
`is_synthetic` flag. But low quality does NOT affect decision_state.

---

## 10. Conflict Handling

If Layer 7 contains conflicting signals (e.g. Source A says "flood zone"
and Source B says "no flood zone"), both appear as separate
informational factors. The DecisionEngine does NOT resolve the conflict.

The `ContextualIntelligenceReference.signal_count` reflects the total
number of signals (including conflicting ones). The reviewer sees both
and investigates.

**Rule:** A conflict does NOT automatically become BLOCKED or
REVIEW_REQUIRED. Conflict resolution is the human reviewer's job.

---

## 11. Failure Handling

| Layer 7 state | DecisionEngine behavior |
|---|---|
| Available with signals | Contextual factors added (informational) |
| Available with 0 signals | `contextual_intelligence.available = True`, `signal_count = 0` |
| Unavailable (error/timeout) | `contextual_intelligence.available = False`. Decision snapshot is IDENTICAL to current behavior. |
| Stale data | Signals included with `freshness = "STALE"`. No state change. |

**Core principle:** Layer 7 failure does NOT change the decision.
The decision is based on RiskAssessment + alerts + evidence — all
Layer 4/5 systems that are independent of Layer 7.

---

## 12. Provenance Chain

```
DecisionIntelligenceSnapshot
  → contextual_intelligence
    → ContextualSignalRef
      → signal_id → IntelligenceSignal (via /intelligence endpoint)
        → SignalProvenance
          → source_id → IntelligenceSource
            → provider
            → source_reference
            → normalization_version
```

The decision snapshot's `DecisionProvenance` gains NO new fields —
Layer 7 provenance is kept in the separate `contextual_intelligence`
field to avoid polluting the risk/evidence/alert provenance.

---

## 13. Privacy Model

| Data type | In decision snapshot? | Source |
|---|---|---|
| signal_id | ✅ (safe reference) | Layer 7 |
| signal_type | ✅ (metadata) | Layer 7 |
| title | ✅ (neutral text) | Layer 7 |
| severity | ✅ (contextual, not risk) | Layer 7 |
| spatial_relation | ✅ (metadata) | Layer 7 |
| distance_meters | ✅ (numeric) | Layer 7 |
| freshness | ✅ (metadata) | Layer 7 |
| source_id | ✅ (safe reference) | Layer 7 |
| provider | ✅ (metadata) | Layer 7 |
| is_synthetic | ✅ (boolean flag) | Layer 7 |
| Raw payloads | ❌ NEVER | — |
| Owner names | ❌ NEVER | — |
| Aadhaar/PAN | ❌ NEVER | — |
| OCR text | ❌ NEVER | — |
| Phone/email/address | ❌ NEVER | — |

---

## 14. API Impact

### `GET /api/v1/parcels/{parcel_id}/decision`

**Response gains one optional field:**

```json
{
  "parcel_id": "PARC001",
  "decision_state": "READY_FOR_REVIEW",
  "decision_factors": [...],
  "contextual_intelligence": {
    "available": true,
    "signal_count": 3,
    "by_category": {"HAZARD": 1, "ENVIRONMENT": 1, "INFRASTRUCTURE": 1},
    "by_severity": {"advisory": 1, "caution": 1, "info": 1},
    "signals": [
      {
        "signal_id": "hazard_zones_v1_flood_zone_PARC001",
        "signal_type": "flood_zone",
        "title": "Flood Zone Intersection",
        "severity": "advisory",
        "spatial_relation": "intersect",
        "distance_meters": null,
        "freshness": "STALE",
        "source_id": "hazard_zones_v1",
        "provider": "fixture",
        "is_synthetic": true
      },
      ...
    ],
    "methodology_version": "7.1.0",
    "engine_version": "intelligence_engine_v1"
  },
  ...
}
```

**Backwards compatibility:** `contextual_intelligence` defaults to
`None`. Existing consumers that don't read it are unaffected.

---

## 15. Frontend Impact

The `DecisionIntelligenceSection` gains an optional expandable
"Contextual Intelligence" subsection at the bottom of the factors list.

- Shows signal count + category breakdown
- Expandable signal list (same rendering as IntelligenceSection)
- SYNTHETIC labels visible
- Freshness badges visible
- Does NOT show risk scores (because there are none)

The existing `IntelligenceSection` (Layer 7 Step 3) remains unchanged
as a standalone panel — the decision panel provides a SUMMARY, the
intelligence panel provides DETAILS.

---

## 16. Database Impact

**ZERO.** No new tables, columns, indexes, or migrations.

The `contextual_intelligence` field is computed on-demand and returned
in the API response. It is NOT persisted.

---

## 17. Migration Impact

**ZERO migrations.** Alembic head remains 0003.

---

## 18. Backwards Compatibility

| Aspect | Compatible? |
|---|---|
| Existing decision_state values | ✅ Unchanged (4 states) |
| Existing decision_factors | ✅ Unchanged (11 existing factors) |
| Existing risk_reference | ✅ Unchanged |
| Existing alert_reference | ✅ Unchanged |
| Existing evidence_reference | ✅ Unchanged |
| Existing provenance | ✅ Unchanged |
| Existing data_completeness | ✅ Formula rebalanced (5→6 checks, ~0.167 each) — values shift slightly but behavior is equivalent |
| New `contextual_intelligence` field | ✅ Optional, defaults to None |
| API consumers ignoring new field | ✅ Unaffected |

---

## 19. Test Strategy

### Tests for the integration (future implementation step)

| # | Test | Invariant |
|---|---|---|
| 1 | Layer 7 unavailable → decision unchanged | decision_state, factors, blocking, unresolved identical to no-intelligence |
| 2 | Layer 7 empty (0 signals) → decision unchanged | contextual_intelligence.available=True, signal_count=0 |
| 3 | Layer 7 stale → decision unchanged | Signals included with freshness=STALE |
| 4 | Layer 7 current → decision unchanged | Signals included with freshness=CURRENT |
| 5 | Layer 7 low quality → decision unchanged | Signals included, quality visible |
| 6 | Layer 7 high quality → decision unchanged | Signals included, quality visible |
| 7 | Layer 7 conflict → both signals present | No winner selected |
| 8 | Multiple signals → all present | Signal count correct |
| 9 | No contextual signals → field is None or empty | Decision identical to current |
| 10 | Deterministic contextual factors | Same intelligence → same contextual factors |
| 11 | Provenance | Every signal traceable to source |
| 12 | Privacy | No PII in decision response |
| 13 | Risk-score preservation | risk_reference.risk_score unchanged |
| 14 | Alert preservation | alert_reference unchanged |
| 15 | Evidence preservation | evidence_reference unchanged |
| 16 | Existing DecisionEngine behavior | All existing tests pass |
| 17 | Backwards compatibility | Response without contextual_intelligence is valid |

**Most critical invariant:** Adding or removing Layer 7 intelligence
MUST NOT change `decision_state`, `blocking_conditions`, or
`unresolved_conditions`.

---

## 20. Security Considerations

| Concern | Mitigation |
|---|---|
| Layer 7 unavailable | Graceful — field = None, no crash |
| Layer 7 timeout | DecisionEngine catches exception, field = None |
| Malformed intelligence | DecisionEngine catches exception, field = None |
| No SSRF | Layer 7 uses fixtures only (no external URLs) |
| No secrets | Layer 7 has no API keys |
| No PII | Only safe metadata transferred |

---

## 21. Performance Considerations

| Check | Assessment |
|---|---|
| N+1 queries | NO — IntelligenceEngine makes its own queries (parcel + 3 providers) |
| Duplicate parcel lookup | MINOR — both engines load the parcel; acceptable for MVP |
| Duplicate geometry retrieval | MINOR — both engines retrieve WKT; acceptable for MVP |
| Timeout risk | LOW — fixture providers are fast (file reads + Shapely) |
| Caching | NONE — computed on-demand (consistent with Layer 6 pattern) |

**Query count:** DecisionEngine (5 queries) + IntelligenceEngine
(~2 queries) = ~7 total. Acceptable for MVP.

---

## 22. Known Limitations

1. Contextual factors are `informational` only — they cannot trigger
   REVIEW_REQUIRED even if a `caution` signal exists. This is BY DESIGN.
   A future step (separately authorized) could add a new Layer 6 rule
   that promotes specific contextual signals to `review` classification.

2. Data completeness formula changes slightly (5→6 checks). Existing
   test expectations may need adjustment.

3. No persistence — contextual intelligence is computed on-demand.

4. No conflict resolution — both signals presented.

5. SYNTHETIC fixture data — contextual factors are based on synthetic
   fixtures, not real government data.

6. Duplicate parcel/WKT queries between DecisionEngine and
   IntelligenceEngine — acceptable for MVP, can be optimized in future.

7. No RAG/LLM/AI/satellite/blockchain.

---

## 23. Explicit Implementation Plan for Next Step

### Step 6: Implement the integration

**Files to create:**
- `backend/app/decision/contextual_models.py` — `ContextualIntelligenceReference`, `ContextualSignalRef`
- `backend/tests/test_layer7_step6_decision_integration.py` — integration tests

**Files to modify:**
- `backend/app/decision/models.py` — Add optional `contextual_intelligence` field to `DecisionIntelligenceSnapshot`
- `backend/app/decision/engine.py` — Load IntelligenceSnapshot, convert signals to informational factors, attach summary
- `backend/app/decision/config.py` — Update methodology version to "6.2.0" (if integration is approved)

**What changes:**
1. DecisionEngine.assess() gains an optional step after building the 11 existing factors
2. It calls IntelligenceEngine.assess() (if available)
3. Each IntelligenceSignal → informational DecisionFactor
4. ContextualIntelligenceReference summary attached to snapshot
5. data_completeness formula gains 6th check

**What does NOT change:**
- decision_state derivation
- blocking_conditions logic
- unresolved_conditions logic
- RiskEngine
- Evidence system
- Alert generation
- Any existing test expectations (except data_completeness value)

**Verification requirements:**
- All 17 test cases from §19
- Existing 691+ backend tests pass
- Existing 260 frontend tests pass
- PostgreSQL verification: decision_state unchanged with/without intelligence
- Privacy: no PII in decision response

---

## Final Recommendation

**Adopt Option C (Contextual Factors as Informational).**

**Technical justification:**
- Smallest safe change that provides meaningful integration
- Zero risk-score changes (proven by design: contextual factors have classification=informational)
- Zero decision-state changes (proven by design: informational factors do not participate in state derivation)
- Full backwards compatibility (optional field, defaults to None)
- Full provenance (contextual_intelligence field carries source/provider/version)
- Full privacy (only safe metadata, no PII)
- Zero migrations (computed on-demand)
- Acceptable performance (~7 queries total)

**Authority preserved:**
- Layer 4 RiskEngine → unchanged
- Layer 5 Evidence → unchanged
- Layer 6 DecisionEngine → gains optional read-only contextual input, state logic unchanged
- Layer 7 Intelligence → unchanged (consumed read-only by DecisionEngine)

**NO SILENT AUTHORITY TRANSFER. NO RISK SCORE CHANGES. NO FABRICATED INTERPRETATION.**

---

**STOP. DO NOT IMPLEMENT THE INTEGRATION YET.**
