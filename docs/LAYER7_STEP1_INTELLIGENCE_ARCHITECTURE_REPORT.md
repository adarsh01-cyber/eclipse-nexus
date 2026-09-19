# ECLIPSE NEXUS — LAYER 7 / STEP 1
## INTELLIGENCE ARCHITECTURE REPORT

---

## 1. What Was Inspected

### Repository components inspected

- **API routes:** 40 registered routes across Layers 1–6 (parcels, risk, evidence, quality, decision)
- **Database:** 19 tables (15 domain + 4 PostGIS system), Alembic head = 0003
- **Layer 3 GIS:** `parcels.geometry` (POLYGON, SRID=4326), `GET /centroid`, `GET /nearby`, `GET /stats` endpoints
- **Layer 4 RiskEngine:** 9 dimensions, 32+1 rules, ALERT_THRESHOLD=60, weights sum to 1.0
- **Layer 5 Evidence:** OCR providers, DocumentEvidence table (versioned), EvidenceQuality (4-tier), EvidenceAdapter
- **Layer 6 DecisionEngine:** DecisionEngine (read-only), GET /parcels/{id}/decision, 4 decision states, 11 factors
- **Frontend:** ParcelDetailPanel with Risk, Decision, Evidence sections; 206 frontend tests
- **Backend tests:** 691 tests passing

### Architecture documents read

- `docs/LAYER6_DECISION_INTELLIGENCE_ARCHITECTURE.md`
- `docs/LAYER6_STEP2_DECISION_ENGINE_IMPLEMENTATION_REPORT.md`
- `docs/LAYER6_STEP3_DECISION_INTELLIGENCE_UI_IMPLEMENTATION_REPORT.md`
- `docs/LAYER6_STEP4_FINAL_E2E_LOCK_REPORT.md`

---

## 2. Architecture Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Intelligence package location | `backend/app/intelligence_layer/` | Distinct from `app/intelligence/` (Layer 5) |
| MVP approach | Deterministic local fixtures | No API keys, no network, fully testable |
| Computation model | On-demand (like Layer 6) | Zero migrations, always fresh |
| Provider pattern | Python classes (like Layer 5 OCRProvider) | Consistent with existing architecture |
| API pattern | GET-only, read-only | Consistent with Layer 6 decision endpoint |
| Spatial queries | PostGIS ST_Intersects/ST_DWithin | Reuses existing Layer 3 infrastructure |
| No new dependencies | None required | Fixtures are plain GeoJSON files |

---

## 3. Sources Considered

### Real sources researched

| Source | Provider | Access | License | MVP? |
|---|---|---|---|---|
| Bhuvan (ISRO) | ISRO/NRSC | WMS/WFS API | Free for government | Future — requires API setup |
| OpenStreetMap | OSM community | Overpass API | ODbL | Future — requires network |
| India WRIS | CWC/MoWR | Web portal | Government data | Future — requires scraping |
| NDMA Disaster Maps | NDMA | Public data | Government data | Future — no API |
| Survey of India | SOI | Purchase/Bhuvan | Restricted | Future — requires purchase |

### MVP sources selected

All 3 MVP sources are **deterministic local fixture files** (GeoJSON):
1. India Hazard Zones (HAZARD) — flood_zone, seismic_zone
2. Environmental Protected Areas (ENVIRONMENT) — forest_reserve, water_body_proximity
3. Infrastructure Proximity (INFRASTRUCTURE) — highway_proximity, railway_proximity

---

## 4. Recommended MVP Sources

3 fixture-based sources, each producing 2 signal types = 6 total signal types.

Each source defines: source_id, provider, category, coverage, license, access_method, update_frequency, authentication_required (false), free_tier (true), fallback (empty signals).

---

## 5. Authority Boundaries

| Layer | Authority | Layer 7 interaction |
|---|---|---|
| Layer 4 RiskEngine | Authoritative risk calculation | NONE — no integration in Step 1 |
| Layer 5 Evidence | Authoritative document/evidence | NONE — no integration in Step 1 |
| Layer 6 DecisionEngine | Authoritative decision state | NONE — no integration in Step 1 |

Future integration (separately authorized): an `IntelligenceAdapter` could produce safe boolean facts for the RiskEngine (like the Evidence Adapter), OR an `intelligence_reference` could be added to the DecisionSnapshot. Neither is implemented now.

---

## 6. Data Contracts

### Core types defined in architecture

- `IntelligenceSource` — source metadata
- `IntelligenceProvider` — adapter protocol
- `IntelligenceSignal` — normalized signal (16 fields)
- `IntelligenceSnapshot` — per-parcel assembly
- `IntelligenceProvenance` — full traceability
- `IntelligenceQuality` — source/spatial/temporal quality
- `SignalProvenance` — per-signal provenance
- `SignalConflict` — conflicting source representation

All types are safe: no raw payloads, no PII, no Aadhaar/PAN.

---

## 7. Privacy/Security Considerations

- API keys never exposed to frontend
- Secrets backend-only (env vars)
- Timeouts on external calls (10s)
- External failures don't crash parcel APIs
- Provider-specific payloads don't leak into core models
- No SSRF (allowlisted URLs only)
- No personal data enters Layer 7
- No Aadhaar/PAN/phone/email/address

---

## 8. Compatibility with Layers 1–6

| Layer | Compatible | Notes |
|---|---|---|
| Layer 1 | ✅ | Uses existing parcels table + geometry |
| Layer 2 | ✅ | No frontend changes in Step 2 |
| Layer 3 | ✅ | Uses existing PostGIS infrastructure |
| Layer 4 | ✅ | NOT modified |
| Layer 5 | ✅ | NOT modified |
| Layer 6 | ✅ | NOT modified |

---

## 9. Proposed Step 2 Scope

Implement:
- `backend/app/intelligence_layer/` package (models, engine, providers, config)
- 3 fixture providers (hazard, environment, infrastructure)
- 3 GeoJSON fixture files
- `GET /api/v1/parcels/{parcel_id}/intelligence` endpoint
- Comprehensive tests
- Zero migrations, zero frontend changes, zero Layer 4/5/6 modifications

---

## 10. Files Created

| Path | Purpose |
|---|---|
| `docs/LAYER7_INTELLIGENCE_ARCHITECTURE.md` | Full architecture document |

## 11. Files Modified

NONE. Architecture-only step.

## 12. Migration Status

**MIGRATIONS: 0.** No new tables, no new columns, no schema changes.

## 13. Implementation Status

**NOT IMPLEMENTED.** Step 1 is architecture-only. No runtime code was
created, modified, or deployed.

## 14. Known Limitations

1. Fixture-based MVP — synthetic intelligence signals
2. No real-time data — fixtures are static
3. No persistence — computed on-demand
4. No Layer 4/5/6 integration — contextual only
5. No conflict resolution — both signals presented
6. Limited geographic coverage — fixtures cover seeded parcels only
7. No satellite processing
8. No notifications

---

## Final PASS / BLOCKED Decision

### PASS criteria — all met:

- ✅ Architecture complete
- ✅ Data source strategy defined
- ✅ MVP sources justified (3 fixture-based)
- ✅ Provenance defined
- ✅ Temporal model defined (4 timestamps)
- ✅ Spatial model defined (PostGIS integration)
- ✅ Quality model defined (distinct from Layer 5)
- ✅ Freshness model defined (CURRENT/RECENT/STALE/UNKNOWN)
- ✅ Conflict strategy defined (unresolved presentation)
- ✅ Failure handling defined (graceful degradation)
- ✅ Security requirements defined (SSRF, secrets, timeouts)
- ✅ Privacy boundary defined (no PII)
- ✅ Layer 4 boundary preserved
- ✅ Layer 5 boundary preserved
- ✅ Layer 6 boundary preserved
- ✅ Future API contract defined
- ✅ Future UI contract defined
- ✅ Step 2 implementation scope defined
- ✅ No runtime implementation performed
- ✅ No migrations
- ✅ No schema changes
- ✅ No existing layer modified unexpectedly

### LAYER 7 STEP 1 STATUS: ✅ PASS

### READY FOR LAYER 7 STEP 2

---

**STOP. DO NOT IMPLEMENT LAYER 7 STEP 2.**
