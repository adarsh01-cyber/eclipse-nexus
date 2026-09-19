# ECLIPSE NEXUS — LAYER 7 / STEP 1
## INTELLIGENCE ARCHITECTURE + DATA SOURCES

---

## 1. Executive Summary

Layer 7 introduces **Contextual Intelligence** — a modular, provider-based
architecture that enriches parcel review with external/public context
(hazards, environment, infrastructure, land-use, temporal changes) WITHOUT
replacing or modifying the authoritative systems already built in
Layers 4–6.

**Key principle:** Layer 7 answers "What additional external/contextual
information should a human reviewer know about this parcel?" — it does
NOT make acquisition decisions, calculate risk scores, or override the
DecisionEngine.

**MVP recommendation:** A small number of defensible, free/public
sources (or deterministic local fixtures) wrapped behind a provider
abstraction, producing normalized `IntelligenceSignal` objects assembled
into an `IntelligenceSnapshot` — computed on-demand, read-only, with
full provenance.

---

## 2. Problem Definition

The existing system (Layers 1–6) provides:

- Parcel facts (Layer 1)
- GIS visualization (Layers 2–3)
- Risk assessment (Layer 4)
- Document evidence + quality (Layer 5)
- Decision intelligence (Layer 6)

**Gap:** A human reviewer looking at a parcel has NO external context —
they cannot see whether the parcel is in a flood zone, near a highway,
in a protected forest area, or subject to a public land-use notice.

Layer 7 fills this gap by providing **contextual intelligence signals**
from external/public sources, presented alongside (not replacing) the
existing risk + evidence + decision outputs.

---

## 3. Layer 7 Responsibility

| Does | Does NOT |
|---|---|
| Fetch external/public contextual data | Replace RiskEngine |
| Normalize external data into signals | Replace Evidence system |
| Attach intelligence to parcels via spatial queries | Replace DecisionEngine |
| Present signals for human review | Calculate risk scores |
| Track provenance + freshness | Create alerts |
| Handle provider failures safely | Make autonomous decisions |
| Support multiple providers | Require paid APIs |
| Expose intelligence via read-only API | Expose secrets to frontend |
| | Introduce personal data / PII |
| | Fabricate intelligence when data is unavailable |

---

## 4. Authority Boundaries

```
Layer 4 RiskEngine         → LOCKED — Layer 7 MUST NOT modify
Layer 5 Evidence system    → LOCKED — Layer 7 MUST NOT modify
Layer 6 DecisionEngine     → LOCKED — Layer 7 MUST NOT modify
Layer 7 Intelligence       → NEW — contextual intelligence ONLY
```

Layer 7 MAY be CONSUMED by a future Layer 6 integration (separately
authorized), but Step 1 does NOT implement that integration.

---

## 5. Intelligence Architecture

```
External Data Source (open government, public datasets, fixtures)
        ↓
Provider Adapter (per-source, normalizes raw → IntelligenceSignal)
        ↓
Normalized Intelligence Signal
        ↓
Spatial Matching (parcel geometry ↔ external feature)
        ↓
Freshness / Quality Assessment
        ↓
Intelligence Snapshot (per-parcel, read-only)
        ↓
Layer 7 API (GET /parcels/{id}/intelligence)
        ↓
Future Visualization (frontend panel)
        ↓
Human Review
```

### Core abstractions

| Abstraction | Purpose |
|---|---|
| `IntelligenceSource` | Metadata about an external data source (name, provider, license, coverage) |
| `IntelligenceProvider` | Adapter that fetches + normalizes data from a source |
| `IntelligenceSignal` | One normalized piece of contextual intelligence for a parcel |
| `IntelligenceSnapshot` | All signals for one parcel, assembled + ready for display |
| `IntelligenceProvenance` | Full traceability: source → provider → retrieval → signal |

---

## 6. Data Source Strategy

### Source evaluation criteria

Every proposed source must define:

- Source name + organization/provider
- Data category
- Geographic coverage (India / state / district / point)
- Temporal coverage (historical / real-time / static)
- Access method (API / file download / fixture)
- Update frequency
- Reliability considerations
- Licensing considerations
- Authentication requirements
- Whether a free/public tier exists
- Whether the source can realistically support the MVP
- Fallback strategy when unavailable

### Source categories

| Category | Purpose | MVP? |
|---|---|---|
| HAZARD | Flood zones, seismic zones, landslide risk | MVP — fixture-based |
| ENVIRONMENT | Forest cover, water bodies, protected areas | MVP — fixture-based |
| INFRASTRUCTURE | Highways, railways, power lines | MVP — fixture-based |
| LAND_USE | Zoning, agricultural, residential, industrial | Future |
| TRANSPORT | Nearest road, rail station, airport distances | Future |
| TEMPORAL_CHANGE | Detected changes over time (satellite) | Future — requires satellite |
| PUBLIC_DATA | Government notices, gazette publications | Future — requires scraping |

---

## 7. Recommended MVP Sources

### MVP approach: Deterministic local fixtures

For the MVP (Step 2), Layer 7 will use **deterministic local fixture
files** (GeoJSON / JSON) that simulate real external data sources. This
approach:

- Requires NO external API keys
- Requires NO network access during development/testing
- Is deterministic (same parcel → same signals, always)
- Supports the full architecture (providers, normalization, provenance)
- Can be upgraded to real API providers in future steps without
  changing the core architecture

### MVP sources (3)

| # | Source name | Category | Fixture type | Coverage | Signals |
|---|---|---|---|---|---|
| 1 | India Hazard Zones | HAZARD | GeoJSON polygons | Synthetic (matches seeded parcels) | flood_zone, seismic_zone |
| 2 | Environmental Protected Areas | ENVIRONMENT | GeoJSON polygons | Synthetic | forest_reserve, water_body_proximity |
| 3 | Infrastructure Proximity | INFRASTRUCTURE | GeoJSON points + lines | Synthetic | highway_proximity, railway_proximity |

### Future real sources (documented, NOT MVP)

| Source | Provider | Access | License | Notes |
|---|---|---|---|---|
| Bhuvan (ISRO) | ISRO/NRSC | WMS/WFS API | Free for government use | India geospatial portal |
| OpenStreetMap | OSM community | Overpass API | ODbL | Global coverage, free |
| India WRIS | CWC/MoWR | Web portal | Government data | Water resources |
| Disaster Management | NDMA | Public data | Government data | Hazard maps |
| SOI Toposheets | Survey of India | Purchase/Bhuvan | Restricted | Survey maps |

---

## 8. Source Reliability Model

### Source metadata

```python
class IntelligenceSource(BaseModel):
    source_id: str                    # "hazard_zones_v1"
    source_name: str                   # "India Hazard Zones"
    provider: str                      # "fixture" (MVP) or "bhuvan" (future)
    data_category: str                # "HAZARD"
    coverage: str                     # "synthetic" or "India"
    license: str                       # "fixture" or "ODbL" or "government"
    access_method: str                # "fixture_file" or "api"
    update_frequency: str             # "static" or "daily" or "on_demand"
    authentication_required: bool    # False for fixtures
    free_tier_available: bool         # True
    retrieved_at: datetime            # When the source data was retrieved
    source_reference: str | None      # URL or file path
```

### Reliability distinction

- **Source-provided confidence:** If the external source includes a
  confidence/accuracy metadata field (e.g. flood map resolution),
  pass it through as `source_confidence`.
- **System-computed confidence:** The system may compute a
  `spatial_confidence` based on the spatial relationship (e.g. parcel
  is fully inside vs. partially overlapping a hazard polygon).

These are NEVER combined into a single "reliability score" without
explicit documentation of the formula.

---

## 9. Temporal Model

| Timestamp | Meaning | Authoritative for |
|---|---|---|
| `observed_at` | When the external phenomenon was observed/recorded | Historical context |
| `effective_at` | When the data became valid (e.g. gazette publication date) | Legal/administrative context |
| `published_at` | When the source published the data | Source freshness |
| `retrieved_at` | When the system fetched the data | System freshness |

**Rule:** `retrieved_at` is NOT the same as `observed_at`. A flood
zone map retrieved today may have been observed in 2019. The system
preserves this distinction — it never silently treats retrieval time
as observation time.

For MVP fixtures, all four timestamps are set to the fixture file's
creation date (documented as "synthetic fixture date").

---

## 10. Geospatial Model

### Integration with Layer 3 GIS

The existing `parcels.geometry` column is a PostGIS `POLYGON(SRID=4326)`.
Layer 7 uses the same PostGIS infrastructure:

```sql
-- Example: find hazard zones that intersect a parcel
SELECT hz.* FROM hazard_zones hz
WHERE ST_Intersects(hz.geometry, parcels.geometry)
```

### Spatial relationships

| Relationship | Use case | PostGIS function |
|---|---|---|
| Intersection | Parcel overlaps a hazard zone | `ST_Intersects` |
| Containment | Parcel is fully inside a protected area | `ST_Contains` |
| Distance | Parcel is within N meters of a highway | `ST_Distance` / `ST_DWithin` |
| Buffer | Parcel is within a 500m buffer of a railway | `ST_Buffer` + `ST_Intersects` |

### Normalized spatial output

Each signal carries:
```python
spatial_relation: str       # "intersect" / "contains" / "within_buffer"
distance_meters: float | None  # Distance to nearest feature (if applicable)
```

---

## 11. Intelligence Signal Schema

```python
class IntelligenceSignal(BaseModel):
    signal_id: str                    # Unique within a snapshot
    parcel_id: str                     # Business parcel_id
    source_id: str                     # IntelligenceSource.source_id
    signal_type: str                   # "flood_zone" / "highway_proximity" / etc.
    title: str                         # "Flood Zone Intersection"
    description: str                   # Neutral, factual description
    value: str | float | bool | None   # Normalized value
    unit: str | None                   # "meters" / "zone_class" / None
    severity: str | None               # "info" / "advisory" / "caution" (NOT risk)
    status: str                        # "active" / "historical" / "unknown"
    observed_at: datetime | None
    effective_at: datetime | None
    retrieved_at: datetime
    spatial_relation: str | None       # "intersect" / "contains" / "within_buffer"
    distance_meters: float | None
    source_reference: str | None       # URL or fixture path
    provenance: SignalProvenance
    quality: IntelligenceQuality
```

### Raw payload separation

Raw external API responses / fixture file contents are NEVER exposed
through the API. Only the normalized `IntelligenceSignal` is returned.
The raw payload is available internally for debugging only.

---

## 12. Signal Taxonomy

### MVP signal types

| Signal type | Category | Description | MVP source |
|---|---|---|---|
| `flood_zone` | HAZARD | Parcel intersects a flood zone polygon | Fixture |
| `seismic_zone` | HAZARD | Parcel is in a seismic zone | Fixture |
| `forest_reserve` | ENVIRONMENT | Parcel overlaps a forest/protected area | Fixture |
| `water_body_proximity` | ENVIRONMENT | Distance to nearest water body | Fixture |
| `highway_proximity` | INFRASTRUCTURE | Distance to nearest highway | Fixture |
| `railway_proximity` | INFRASTRUCTURE | Distance to nearest railway line | Fixture |

### Severity levels (NOT risk levels)

| Severity | Meaning |
|---|---|
| `info` | Informational context — no action required |
| `advisory` | Advisory context — reviewer should be aware |
| `caution` | Caution context — reviewer should investigate further |

**Critical:** Severity is NOT risk severity. A `caution` signal does
NOT mean the parcel is "risky" — it means the reviewer should
investigate the contextual factor.

---

## 13. Intelligence Quality

### Distinct from Layer 5 EvidenceQuality

| Evidence Quality (Layer 5) | Intelligence Quality (Layer 7) |
|---|---|
| OCR extraction confidence | Source availability |
| Field completeness | Spatial match confidence |
| Provenance completeness | Temporal freshness |
| Validation status | Provider reliability |

### Intelligence quality model

```python
class IntelligenceQuality(BaseModel):
    source_available: bool             # Was the source reachable?
    spatial_confidence: float          # 0.0–1.0 (1.0 = full overlap, 0.5 = partial)
    temporal_freshness: str            # "current" / "recent" / "stale" / "unknown"
    data_completeness: float           # 0.0–1.0 (ratio of expected fields present)
    provider_reliability: str          # "verified" / "fixture" / "unknown"
```

---

## 14. Freshness Model

| Freshness state | Condition | Meaning |
|---|---|---|
| `CURRENT` | Data retrieved within 30 days | Up-to-date |
| `RECENT` | Retrieved within 90 days | Recently updated |
| `STALE` | Retrieved > 90 days ago | May be outdated |
| `UNKNOWN` | No retrieval timestamp | Cannot determine |

**Rule:** A stale source is represented as `STALE` context — NOT as
"dangerous" or "high risk." The reviewer sees that the intelligence
may be outdated and can decide whether to seek fresh data.

---

## 15. Conflict Handling

### Architecture (NOT implemented in Step 1)

When two sources disagree (e.g. Source A says "flood zone" and Source B
says "no flood zone"):

```python
class SignalConflict(BaseModel):
    signal_type: str                   # "flood_zone"
    conflicting_sources: list[str]     # ["source_a", "source_b"]
    values: dict[str, Any]            # {"source_a": True, "source_b": False}
    conflict_status: str              # "unresolved"
```

**Rule:** The system does NOT silently select one source as truth. It
presents the conflict and lets the human reviewer investigate.

---

## 16. Provider Failure Handling

| Failure mode | Behavior |
|---|---|
| Provider unavailable | Return empty signals for that source + `source_available: false` |
| Rate limited | Return cached data if available + `source_available: false` (no retry loop) |
| Malformed response | Log error, return empty signals, do NOT crash the API |
| Partially available | Return available signals, mark missing ones as `unknown` |
| Outside coverage | Return empty signals (no error) |
| Stale data | Return signals with `temporal_freshness: "stale"` |
| Timeout | Return empty signals after timeout, log the timeout |

**Core principle:** No data ≠ negative intelligence. If a provider is
unavailable, the system says "intelligence unavailable for this source"
— it does NOT say "the parcel is safe" or "no hazards."

---

## 17. External API Security

| Requirement | Implementation (future) |
|---|---|
| API keys never exposed to frontend | Keys stored in backend env vars only |
| Secrets backend-only | Never returned in API responses |
| Timeouts on external calls | 10s timeout per provider call |
| External failures don't crash parcel APIs | Try/except per provider, graceful degradation |
| External responses validated | Pydantic schema validation on raw response |
| Provider payloads don't leak into core models | Raw payload kept in provider adapter only |
| No SSRF | Only allowlisted provider URLs (no user-supplied URLs) |
| Payload size limits | Reject responses > 10MB |

---

## 18. Caching Strategy

### MVP: On-demand retrieval (no cache)

For Step 2, intelligence is computed on-demand from fixture files —
no caching infrastructure needed.

### Future: Cached retrieval

When real API providers are added:
- Cache normalized signals in a `intelligence_signals` table
- TTL based on source update frequency
- Refresh endpoint: `POST /parcels/{id}/intelligence/refresh`
- Stale-while-revalidate pattern

**NOT implemented in Step 1 or Step 2.**

---

## 19. Persistence Strategy

### MVP: Computed on-demand (no persistence)

The `IntelligenceSnapshot` is computed from fixture files on each
request — identical to how Layer 6 DecisionEngine works.

### Future: Persisted signals

If persistence is needed:
- New `intelligence_signals` table (one row per signal per parcel)
- New `intelligence_sources` table (source registry)
- Migration required
- TTL-based refresh

**NOT implemented in Step 1 or Step 2. Zero migrations.**

---

## 20. Privacy

| Data type | Enters external requests? | Retained? | Displayed? | Logged? |
|---|---|---|---|---|
| Parcel geometry (polygon) | Yes (for spatial queries) | In snapshot only | Yes (as spatial_relation) | No |
| Parcel ID | Yes | In snapshot | Yes | No |
| Owner name | NO | NO | NO | NO |
| Aadhaar/PAN | NO | NO | NO | NO |
| Phone/email/address | NO | NO | NO | NO |
| External feature properties | From provider only | Normalized only | Normalized only | No |

**Rule:** Layer 7 operates on parcel geometry + public contextual
datasets ONLY. It never introduces personal data.

---

## 21. Auditability

### Provenance chain

```
Parcel
  → IntelligenceSource (source_id, provider, license)
    → Provider Adapter (normalization_version)
      → IntelligenceSignal (signal_type, value, spatial_relation)
        → IntelligenceSnapshot (methodology_version, engine_version)
```

Each signal carries `SignalProvenance`:
```python
class SignalProvenance(BaseModel):
    source_id: str
    provider: str
    source_reference: str | None     # URL or fixture path
    normalization_version: str
    retrieved_at: datetime
    observed_at: datetime | None
```

---

## 22. Versioning

| Version field | Purpose | Initial value |
|---|---|---|
| `intelligence_schema_version` | Signal schema version | "7.1.0" |
| `provider_version` | Per-provider adapter version | "fixture_v1" |
| `normalization_version` | Normalization logic version | "norm_v1" |
| `methodology_version` | Overall intelligence methodology | "7.1.0" |

Versioning allows future changes without silently changing the meaning
of historical intelligence.

---

## 23. Layer 4 Integration Boundary

### Current state: NO integration

Layer 7 does NOT feed into the RiskEngine. The existing 9 risk
dimensions + 32+1 rules are UNCHANGED.

### Future integration (separately authorized only)

If a future step determines that an intelligence signal should
influence risk (e.g. "parcel in flood zone → geospatial risk"):

1. A new risk rule (e.g. GEO-004) would be added — following the same
   pattern as DOC-004 in Layer 5 Step 7.
2. The Evidence Adapter pattern would be extended: an
   `IntelligenceAdapter` would produce safe boolean facts.
3. The RiskEngine would consume those facts via `ParcelFacts`.
4. The RiskEngine config (weights, thresholds) would remain unchanged.

**This decision is NOT made in Step 1.**

---

## 24. Layer 6 Integration Boundary

### Current state: NO integration

Layer 7 does NOT feed into the DecisionEngine. The decision state
is derived solely from RiskAssessment + alerts + evidence.

### Future integration (separately authorized only)

If a future step determines that intelligence should appear in the
DecisionIntelligenceSnapshot:

1. A new `intelligence_reference` field would be added to
   `DecisionIntelligenceSnapshot` (optional, defaults to None).
2. The DecisionEngine would load the IntelligenceSnapshot and
   reference it (read-only — no state change based on intelligence).
3. The decision state derivation would remain UNCHANGED — intelligence
   is informational context, not a decision factor.

**This decision is NOT made in Step 1.**

---

## 25. Future API Contract

### Conceptual endpoints (NOT implemented in Step 1)

```
GET /api/v1/parcels/{parcel_id}/intelligence
  → 200: IntelligenceSnapshot
  → 404: Parcel not found

GET /api/v1/parcels/{parcel_id}/intelligence/summary
  → 200: { signal_count, by_category, by_severity, sources }
  → 404: Parcel not found

GET /api/v1/intelligence/sources
  → 200: list[IntelligenceSource]
```

### Response: IntelligenceSnapshot

```json
{
  "parcel_id": "PARC001",
  "generated_at": "2026-09-18T19:00:00Z",
  "signals": [...],
  "sources": [...],
  "summary": {
    "total_signals": 4,
    "by_category": {"HAZARD": 2, "ENVIRONMENT": 1, "INFRASTRUCTURE": 1},
    "by_severity": {"info": 2, "advisory": 1, "caution": 1}
  },
  "provenance": {
    "methodology_version": "7.1.0",
    "engine_version": "intelligence_engine_v1",
    "sources_consulted": ["hazard_zones_v1", "env_zones_v1", "infra_v1"]
  }
}
```

### Error behavior

| Condition | HTTP | Body |
|---|---|---|
| Parcel not found | 404 | `{"detail": "Parcel not found: PARC999"}` |
| No intelligence available | 200 | Empty signals array + `summary.total_signals: 0` |
| Provider failure | 200 | Signals from failed source marked `source_available: false` |

---

## 26. Future Frontend Contract

### IntelligencePanel (future — not Step 1)

Renders below the Decision Intelligence section in ParcelDetailPanel:

```
INTELLIGENCE
├── Signal: Flood Zone Intersection [ADVISORY]
│   Source: India Hazard Zones (fixture)
│   Spatial: intersects
│   Observed: 2024-01-15
│   Freshness: STALE
├── Signal: Highway Proximity [INFO]
│   Source: Infrastructure Proximity (fixture)
│   Distance: 340 meters
│   Freshness: CURRENT
└── Provenance: methodology 7.1.0, engine intelligence_engine_v1
```

### UI rules

- Severity badges have text labels (not color-only)
- Freshness indicators show CURRENT/RECENT/STALE/UNKNOWN
- Source provenance is expandable
- No raw external payload rendered
- No personal data displayed
- "Intelligence unavailable" shown when no signals exist

---

## 27. MVP Scope

### MUST HAVE (Step 2)

- `IntelligenceSource` + `IntelligenceProvider` abstractions
- 3 fixture-based providers (hazard, environment, infrastructure)
- `IntelligenceSignal` normalization
- `IntelligenceSnapshot` computation (on-demand, read-only)
- `GET /api/v1/parcels/{parcel_id}/intelligence` endpoint
- Full provenance
- Freshness model
- Quality model
- Privacy (no PII, no raw payloads)
- Tests

### SHOULD HAVE (future Step 3)

- Frontend IntelligencePanel component
- Signal cards with severity + freshness
- Source provenance display
- Spatial relationship display

### FUTURE (post-MVP)

- Real API providers (Bhuvan, OSM, etc.)
- Caching layer
- Persistence (`intelligence_signals` table)
- Conflict resolution UI
- Layer 4 integration (new GEO-004 rule)
- Layer 6 integration (intelligence_reference in decision snapshot)
- Satellite change detection
- Scheduled ingestion

---

## 28. Failure Modes

| Failure | Behavior |
|---|---|
| Provider unavailable | Empty signals, `source_available: false` |
| Invalid response | Log + empty signals, no crash |
| Timeout | Empty signals after 10s, log timeout |
| Rate limit | Empty signals, log rate limit |
| Empty coverage | Empty signals (no error) |
| Stale data | Signals with `freshness: "stale"` |
| Conflicting data | Both signals returned, `conflict_status: "unresolved"` |
| Geometry mismatch | Empty signals for that source |
| Invalid coordinates | 400 error from API |
| Missing timestamp | `freshness: "unknown"` |
| Unsupported jurisdiction | Empty signals |

---

## 29. Security Threat Model

| Threat | Mitigation |
|---|---|
| SSRF | Only allowlisted provider URLs; no user-supplied URLs |
| Secret leakage | Keys in backend env vars; never in API responses or frontend |
| Malicious external payloads | Pydantic validation on all external responses; reject oversized |
| Rate limiting | Per-provider rate limits; graceful degradation |
| Provider abuse | Circuit breaker pattern (future); timeout enforcement |
| Untrusted URLs | URL allowlist (no dynamic URL construction from user input) |
| Dependency risk | Minimal external dependencies; fixture-first approach |

---

## 30. Testing Strategy

### Unit tests (Step 2)

| Test group | Description |
|---|---|
| Signal normalization | Raw fixture → IntelligenceSignal |
| Spatial matching | Parcel geometry ↔ fixture polygon |
| Freshness computation | Timestamp → freshness state |
| Quality computation | Source availability + spatial confidence |
| Provenance | Every signal traceable to source |
| Determinism | Same parcel → same signals |
| Privacy | No PII in any output |

### Integration tests (Step 2)

| Test group | Description |
|---|---|
| Parcel → Intelligence | Snapshot for real parcel |
| Provider failure | Graceful degradation |
| Empty coverage | No signals, no error |
| Multiple providers | All providers contribute |

### API tests (Step 2)

| Test group | Description |
|---|---|
| Response schema | All fields present |
| Parcel 404 | Correct error |
| Empty intelligence | 200 with 0 signals |
| Deterministic response | Same input → same output |

### Frontend tests (Step 3)

| Test group | Description |
|---|---|
| Signal rendering | All signal types displayed |
| Severity badges | Text labels present |
| Freshness display | Correct state shown |
| Provenance | Expandable, safe metadata |
| Empty state | "No intelligence available" |
| Error state | Inline retry |

---

## 31. Technology Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Backend framework | FastAPI (existing) | No new framework |
| Database | PostgreSQL/PostGIS (existing) | Spatial queries via ST_Intersects etc. |
| Fixture format | GeoJSON | Standard, human-readable, PostGIS-compatible |
| Provider pattern | Python classes (like Layer 5 OCRProvider) | Consistent with existing architecture |
| API pattern | GET-only, read-only (like Layer 6 decision) | Consistent with Layer 6 |
| Frontend | Next.js + TypeScript (existing) | No new framework |
| No new dependencies | None required for Step 2 | Fixtures are plain JSON/GeoJSON files |

---

## 32. Risks and Limitations

1. **Fixture-based MVP** — intelligence signals are synthetic. Real
   data requires real provider integration (future step).

2. **No real-time data** — fixtures are static. A future step can add
   scheduled ingestion or on-demand API calls.

3. **No persistence** — snapshots are computed on-demand. If
   intelligence is needed for historical analysis, a future table
   + migration is required.

4. **No Layer 4/6 integration** — intelligence is contextual only.
   A future step must be separately authorized to feed intelligence
   into risk or decision calculations.

5. **No conflict resolution** — when sources disagree, both signals
   are presented. Resolution is the human reviewer's job.

6. **Geographic coverage limited** — MVP fixtures cover only seeded
   parcels. Real coverage requires real provider data.

7. **No satellite processing** — temporal change detection requires
   satellite imagery processing, which is out of scope.

8. **No notifications** — out of scope.

---

## 33. Step 2 Implementation Plan

### Scope

Implement the intelligence engine + provider abstraction + 3 fixture
providers + read-only API + tests.

### Files to create

| Path | Purpose |
|---|---|
| `backend/app/intelligence_layer/__init__.py` | Package init (distinct from `app/intelligence/` which is Layer 5) |
| `backend/app/intelligence_layer/config.py` | Constants (freshness thresholds, methodology version) |
| `backend/app/intelligence_layer/models.py` | Pydantic models (IntelligenceSignal, IntelligenceSnapshot, etc.) |
| `backend/app/intelligence_layer/engine.py` | IntelligenceEngine — loads providers, computes snapshot |
| `backend/app/intelligence_layer/providers/base.py` | IntelligenceProvider protocol + base class |
| `backend/app/intelligence_layer/providers/hazard_provider.py` | Hazard zones fixture provider |
| `backend/app/intelligence_layer/providers/environment_provider.py` | Environment zones fixture provider |
| `backend/app/intelligence_layer/providers/infrastructure_provider.py` | Infrastructure proximity fixture provider |
| `backend/app/api/v1/endpoints/intelligence_layer.py` | GET /parcels/{id}/intelligence endpoint |
| `backend/tests/test_layer7_step2_intelligence.py` | Tests |
| `backend/fixtures/intelligence/hazard_zones.geojson` | Hazard fixture |
| `backend/fixtures/intelligence/environment_zones.geojson` | Environment fixture |
| `backend/fixtures/intelligence/infrastructure.geojson` | Infrastructure fixture |

### Files to modify

| Path | Change |
|---|---|
| `backend/app/api/v1/api.py` | Register intelligence router |

### No migrations. No frontend changes. No Layer 4/5/6 modifications.

---

## 34. Compatibility with Layers 1–6

| Layer | Compatible? | Notes |
|---|---|---|
| Layer 1 (Foundation) | ✅ | Uses existing parcels table + geometry |
| Layer 2 (Command Center UI) | ✅ | No frontend changes in Step 2 |
| Layer 3 (GIS) | ✅ | Uses existing PostGIS infrastructure |
| Layer 4 (RiskEngine) | ✅ | NOT modified; no integration in Step 1 |
| Layer 5 (Evidence) | ✅ | NOT modified; no integration in Step 1 |
| Layer 6 (DecisionEngine) | ✅ | NOT modified; no integration in Step 1 |

---

## 35. Architecture Quality Bar

| Criterion | Status |
|---|---|
| Based on actual repository inspection | ✅ |
| Compatible with Layer 4 | ✅ |
| Compatible with Layer 5 | ✅ |
| Compatible with Layer 6 | ✅ |
| RiskEngine authority preserved | ✅ |
| Evidence authority preserved | ✅ |
| DecisionEngine authority preserved | ✅ |
| No duplicate risk calculation | ✅ |
| No unsupported inference | ✅ |
| Deterministic | ✅ (fixture-based) |
| Explainable | ✅ (full provenance) |
| Auditable | ✅ (provenance chain) |
| Privacy-safe | ✅ (no PII) |
| No unnecessary schema changes | ✅ (zero migrations) |
| No premature implementation | ✅ (architecture only) |
| Future API contract is clear | ✅ |
| Future frontend contract is clear | ✅ |
| Edge cases are defined | ✅ |
| Test strategy is complete | ✅ |
| Step 2 scope is defined | ✅ |

### LAYER 7 STEP 1 STATUS: ✅ PASS

---

**STOP. DO NOT IMPLEMENT LAYER 7 STEP 2.**
