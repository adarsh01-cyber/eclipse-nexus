# ECLIPSE NEXUS — LAYER 3 AUDIT & DESIGN
## GIS PARCEL INTELLIGENCE

> Status: **DESIGN ONLY** — no implementation has been done.
> Layer 0 (Fable 5) preserved. Layer 1 (backend) preserved.
> Layer 2 (Command Center UI) preserved.
> This document is the authoritative reference for implementing Layer 3.

---

## Table of Contents

1. [Existing GIS Capabilities](#1-existing-gis-capabilities)
2. [Missing GIS Capabilities](#2-missing-gis-capabilities)
3. [Backend Changes Required](#3-backend-changes-required)
4. [Frontend Changes Required](#4-frontend-changes-required)
5. [Database / Index Changes Required](#5-database--index-changes-required)
6. [API Endpoints Required](#6-api-endpoints-required)
7. [Map Interaction Changes](#7-map-interaction-changes)
8. [Performance Strategy](#8-performance-strategy)
9. [Files to Create](#9-files-to-create)
10. [Files to Modify](#10-files-to-modify)
11. [Layer 3 Implementation Order](#11-layer-3-implementation-order)
12. [Summary](#12-summary)

---

## 1. Existing GIS Capabilities

### 1.1 Backend (verified by inspection)

| Capability | Status | Where |
|---|---|---|
| PostGIS extension enabled | ✅ EXISTS | `alembic/versions/0001_init_schema.py` line 25: `CREATE EXTENSION IF NOT EXISTS postgis` |
| `parcels.geometry` column `Geometry(POLYGON, 4326)` | ✅ EXISTS | `models/parcel.py` line 42 |
| GiST spatial index on `parcels.geometry` | ✅ EXISTS | Migration 0001 auto-creates `idx_parcels_geometry ON parcels USING gist (geometry)` |
| `parcels.project_id` FK indexed | ✅ EXISTS | Migration 0002 `ix_parcels_project_id` |
| Geometry serialized to GeoJSON dict on API output | ✅ EXISTS | `schemas/_shared.py` `serialize_geometry()` via `to_shape().__geo_interface__` |
| `GET /api/v1/parcels/?limit=N` (pagination only) | ✅ EXISTS | `endpoints/parcels.py` `read_parcels()` |
| `GET /api/v1/parcels/{parcel_id}` (by business id) | ✅ EXISTS | `endpoints/parcels.py` `read_parcel()` |
| `GET /api/v1/projects/` (paginated) | ✅ EXISTS | `endpoints/projects.py` |
| `GET /api/v1/projects/{id}` | ✅ EXISTS | `endpoints/projects.py` |
| Seed parcels have real WKT polygons (SRID 4326) | ✅ EXISTS | `seeds/seed_layer1.py` `_geom_wkt()` builds `WKTElement(poly.wkt, srid=4326)` |
| Async SQLAlchemy 2.x + asyncpg | ✅ EXISTS | `db/session.py` |

### 1.2 Frontend (Layer 2 — verified by inspection)

| Capability | Status | Where |
|---|---|---|
| Single persistent Mapbox instance | ✅ EXISTS | `MapCanvas.tsx` (instance stored in `useRef`, exposed via `MapContext`) |
| Map style `light-v11` | ✅ EXISTS | `MapCanvas.tsx` line 41 |
| GeoJSON source `parcels-source` | ✅ EXISTS | `ParcelLayer.tsx` line 70-73 |
| Three render layers: `parcels-fill`, `parcels-line`, `parcels-highlight` | ✅ EXISTS | `ParcelLayer.tsx` lines 75-111 |
| Risk-based fill coloring via `case` expression | ✅ EXISTS | `ParcelLayer.tsx` lines 80-86 |
| Click → `onSelectParcel(parcelId)` | ✅ EXISTS | `ParcelLayer.tsx` lines 143-152 |
| Hover → popup with parcel_id / owner / area / risk | ✅ EXISTS | `ParcelLayer.tsx` lines 154-196 |
| Highlight filter on selected `parcel_id` | ✅ EXISTS | `ParcelLayer.tsx` lines 129-136 |
| `ParcelFlyTo` (naive centroid, client-side) | ✅ EXISTS | `ParcelPopup.tsx` `centroidOf()` averages polygon coords |
| `useMap()` hook for descendants to access map instance | ✅ EXISTS | `map/useMap.ts` |
| UI state: `selectedProjectId`, `selectedParcelId`, `activeView` | ✅ EXISTS | `store/UIContext.tsx` |
| `useApi()` fetch hook with AbortController + 404-null | ✅ EXISTS | `hooks/useApi.ts` |
| Map legend overlay (bottom-left) | ✅ EXISTS | `MapLegend.tsx` |
| `GET /api/v1/parcels/?limit=1000` fetch on shell mount | ✅ EXISTS | `app/command-center/page.tsx` line 47 |

### 1.3 Summary

**12 backend GIS capabilities exist** (column, index, extension, serializer,
list/get endpoints). **15 frontend GIS capabilities exist** (map lifecycle,
source/layers, interactions, flyTo, state).

**What works today:** A user can see parcels on the map, click one, see its
details, hover to see a popup, and the map flies to the selected parcel. All
336 seed parcels load in one shot.

---

## 2. Missing GIS Capabilities

| # | Capability | Why it matters |
|---|---|---|
| M1 | **Viewport-aware parcel loading** | Currently loads 1000 parcels at once regardless of viewport. Layer 3 must fetch only parcels intersecting the current map bounds. |
| M2 | **Bounding-box query parameter** | Backend `GET /parcels/` has no `bbox` query param. Cannot do viewport filtering without it. |
| M3 | **Project spatial filter on `GET /parcels/`** | `parcels.project_id` exists and is indexed, but `GET /parcels/` doesn't accept `project_id` as a filter. TopBar project selector has no effect on the map today. |
| M4 | **Nearby parcel search** | No endpoint to find parcels within `X` meters of a given `parcel_id`. Required for "nearby parcel analysis" (Layer 3 requirement C). |
| M5 | **Area statistics endpoint** | No endpoint to compute total area / count / acquisition progress / risk-level area for a viewport or project. The Overview panel currently does this client-side — works for 336 parcels but won't scale. |
| M6 | **Server-side centroid** | `ParcelFlyTo` computes the centroid client-side by averaging polygon coordinates. For complex polygons this is wrong (it should use `ST_Centroid` or `ST_PointOnSurface`). Server should provide a centroid. |
| M7 | **Geometry simplification at low zoom** | At zoom < 8, rendering 1000 detailed polygons kills performance. Need `ST_Simplify` based on zoom level. (Optional for hackathon MVP — documented as a Layer 3.1+ concern.) |
| M8 | **Mapbox `moveend` → refetch** | No `map.on('moveend')` listener to trigger viewport refetch. |
| M9 | **Project geometry / bounding box** | `projects` table has no geometry column. Can't render project boundaries or auto-zoom to a project. (Optional — can be derived from parcels' union.) |
| M10 | **Spatial `parcel_id` lookup by point** | No "click anywhere on map, get the parcel" — current click only works if a parcel feature is rendered. Acceptable for MVP since parcel features cover the area of interest. |

---

## 3. Backend Changes Required

### 3.1 New endpoints (additive only — no breaking changes)

All new endpoints live under `/api/v1` and follow the existing router
pattern. They extend, never replace, the existing Layer 1 endpoints.

#### A. `GET /api/v1/parcels/` — extend with optional query params

```
GET /api/v1/parcels/?west=77.0&south=27.0&east=78.0&north=28.0&project_id=1&limit=1000
```

- **`west`, `south`, `east`, `north`** (all floats, all optional, all-or-nothing):
  if all four are present, filter
  `WHERE ST_Intersects(geometry, ST_MakeEnvelope(west, south, east, north, 4326))`.
  Uses the existing GiST index.
- **`project_id`** (int, optional): filter `WHERE parcels.project_id = :project_id`.
  Uses the existing `ix_parcels_project_id` index.

Backward-compatible: when none of the new params are present, behaviour is
identical to Layer 1.

#### B. `GET /api/v1/parcels/{parcel_id}/nearby?radius_meters=500&limit=20`

Returns parcels whose geometry is within `radius_meters` of the centroid of
the parcel identified by `parcel_id`. Uses PostGIS `ST_DWithin`
(GiST-accelerated).

Response: `Parcel[]` (same schema as `GET /parcels/`). The parcel itself is
excluded.

#### C. `GET /api/v1/parcels/{parcel_id}/centroid`

Returns the **server-computed centroid** via `ST_PointOnSurface(geometry)`
(always lands inside the polygon, unlike `ST_Centroid` which may fall
outside for concave shapes).

Response:
```json
{
  "parcel_id": "PARC001",
  "centroid": { "type": "Point", "coordinates": [78.005, 27.005] }
}
```

New schema: `ParcelCentroid` in `schemas/parcel.py` (or new
`schemas/gis.py`).

#### D. `GET /api/v1/parcels/stats?project_id=1&west=...&south=...&east=...&north=...`

Returns aggregated statistics using PostGIS / SQL aggregation. Computes:

- `total_parcels` (count)
- `total_area_ha` (sum of `area_ha`, or `ST_Area(geometry)::numeric` if
  `area_ha` is null)
- `acquisition_area_ha` (sum of `area_ha` for parcels with an award)
- `paid_area_ha` (sum of `area_ha` for parcels with
  `paid_amount >= award_amount`)
- `risk_buckets` (`{ low, medium, high, critical, unknown }` counts AND area sums)

All filters (`project_id`, `bbox`) supported — same semantics as the
extended `GET /parcels/`.

New schema: `ParcelStats` in `schemas/parcel.py` (or new `schemas/gis.py`).

### 3.2 New schema additions (additive)

In a new `schemas/gis.py`:

```python
class ParcelCentroid(BaseModel):
    parcel_id: str
    centroid: dict | None  # GeoJSON Point

class ParcelStatsBucket(BaseModel):
    count: int
    area_ha: float | None

class ParcelStats(BaseModel):
    total_parcels: int
    total_area_ha: float | None
    acquisition_area_ha: float | None
    paid_area_ha: float | None
    risk_buckets: dict[str, ParcelStatsBucket]
    bbox: dict | None  # the bbox the stats were computed for, if any
    project_id: int | None
```

### 3.3 No model changes required

The `Parcel` model already has everything needed:

- `geometry` (PostGIS POLYGON, 4326)
- `project_id` (FK, indexed)
- `area_ha` (Numeric 10,3)
- `risk_score` (Integer 0-100)
- `award_amount`, `paid_amount` (Numeric 12,2)

**No new columns. No new relationships. No new tables.**

### 3.4 No new dependencies required

`geoalchemy2`, `shapely`, `sqlalchemy[asyncio]`, `asyncpg` are all already
installed and used.

---

## 4. Frontend Changes Required

### 4.1 Map viewport tracking (NEW)

New component `MapViewport` (headless) that:

- Listens to `map.on('moveend')`
- Debounces 300ms
- Computes the bounding box: `map.getBounds()` → `{ west, south, east, north }`
- Calls a callback with the new bbox

The bbox is stored in `UIContext` as `mapBbox` and used by `useApi` to
drive the parcel refetch.

### 4.2 Layer 3 hooks (NEW)

```typescript
// hooks/useParcelsInBbox.ts — viewport-aware parcel fetching
export function useParcelsInBbox(bbox, projectId): {
  parcels: Parcel[] | null;
  loading: boolean;
  error: ApiRequestError | null;
}

// hooks/useParcelStats.ts — area statistics for current viewport/project
export function useParcelStats(bbox, projectId): {
  stats: ParcelStats | null;
  loading: boolean;
  error: ApiRequestError | null;
}

// hooks/useNearbyParcels.ts — nearby parcel search
export function useNearbyParcels(parcelId, radiusMeters): {
  nearby: Parcel[] | null;
  loading: boolean;
}
```

### 4.3 UIContext extensions (additive)

Add to `UIContext`:

```typescript
mapBbox: { west: number; south: number; east: number; north: number } | null;
setMapBbox: (bbox: ... | null) => void;
nearbyRadiusMeters: number;  // default 500
setNearbyRadiusMeters: (r: number) => void;
showNearby: boolean;
setShowNearby: (v: boolean) => void;
```

### 4.4 New components (additive)

- `components/map/MapViewport.tsx` — headless `moveend` listener
- `components/map/NearbyParcelLayer.tsx` — renders nearby parcels as a
  separate GeoJSON source with a distinct outline style (sky-blue)
- `components/panels/ParcelStatsPanel.tsx` — small panel showing viewport
  stats (replaces client-side aggregation in OverviewPanel)
- `components/panels/NearbyPanel.tsx` — panel section under
  ParcelDetailPanel showing nearby parcels

### 4.5 ParcelLayer changes (modify, non-breaking)

- Accept a `parcels` prop that already reflects the viewport filter
  (no change to the component itself — the change is in what data is fed
  to it)
- Add a new source `nearby-source` and layer `nearby-fill` for nearby
  visualization (or use a separate `NearbyParcelLayer`)

### 4.6 ParcelFlyTo changes (modify)

Replace the client-side `centroidOf()` with a fetch to
`GET /api/v1/parcels/{parcel_id}/centroid`. Cache the result in a
`useRef` so we don't refetch on every selection of the same parcel.

### 4.7 ParcelListPanel changes (modify, non-breaking)

When a `project_id` is selected in the TopBar, the list filters by
project. The filter is applied via the `useApi` query params
(server-side), not client-side.

### 4.8 TopBar changes (modify)

Add a project selector dropdown that, when changed, sets
`selectedProjectId` in `UIContext`. The existing TopBar already shows the
project name; we add a `<select>` to switch between projects.

### 4.9 OverviewPanel changes (modify, non-breaking)

Replace client-side aggregation with `useParcelStats()`. The KPI tiles
now show viewport-scoped stats (or global stats if no bbox filter is
active). Acquisition progress and risk distribution come from the server.

---

## 5. Database / Index Changes Required

### 5.1 None required for MVP

The existing GiST index `idx_parcels_geometry` already supports
`ST_Intersects` and `ST_DWithin` queries efficiently. The existing
`ix_parcels_project_id` already supports project filtering.

### 5.2 Optional Layer 3.1+ optimization

Add a functional index on `ST_Centroid(geometry)` if server-side centroid
queries become a hotspot:

```sql
CREATE INDEX idx_parcels_centroid ON parcels USING gist (ST_Centroid(geometry));
```

Not needed for the 336-parcel MVP.

### 5.3 Optional: project bounding box materialized view

If "zoom to project" becomes a feature, add a materialized view
`project_bboxes` that pre-computes `ST_Extent(parcels.geometry)` per
project. Refresh on parcel insert/update. Not needed for Layer 3 MVP.

---

## 6. API Endpoints Required

| # | Method | Path | Purpose | Layer 1 had it? |
|---|---|---|---|---|
| 1 | GET | `/api/v1/parcels/` | List parcels — EXTEND with `west/south/east/north` + `project_id` query params | ✅ existed, EXTENDED |
| 2 | GET | `/api/v1/parcels/{parcel_id}/centroid` | Server-computed centroid via `ST_PointOnSurface` | NEW |
| 3 | GET | `/api/v1/parcels/{parcel_id}/nearby?radius_meters=500&limit=20` | Nearby parcels via `ST_DWithin` | NEW |
| 4 | GET | `/api/v1/parcels/stats?project_id=&west=&south=&east=&north=` | Aggregated stats via SQL `SUM/COUNT/GROUP BY` | NEW |
| 5 | GET | `/api/v1/projects/` | List projects — already exists, no change needed | ✅ exists |
| 6 | GET | `/api/v1/projects/{id}` | Get project — already exists, no change needed | ✅ exists |

**Total: 1 endpoint extended, 3 endpoints new.** All additive — no Layer 1
endpoint changes.

---

## 7. Map Interaction Changes

### 7.1 Viewport-aware loading

- On map `moveend` (debounced 300ms), compute bbox and store in
  `UIContext.mapBbox`
- `useParcelsInBbox` watches `mapBbox` and refetches
- `ParcelLayer` receives the new parcels array and calls `source.setData()`
  (existing pattern — no change to the layer component itself)

### 7.2 Project filter

- TopBar project selector sets `UIContext.selectedProjectId`
- The parcel fetch hook includes `project_id` as a query param when set
- Map and list both reflect the filter

### 7.3 Selected parcel centering

- Replace client-side `centroidOf()` with
  `GET /parcels/{id}/centroid`
- Cache result per parcel_id in a `Map<string, [lng, lat]>` ref

### 7.4 Nearby parcel visualization

- New `NearbyParcelLayer` renders a second GeoJSON source
  (`nearby-source`) with a distinct outline style (sky-blue, thicker line)
- Toggled by a "Show nearby" button in the parcel detail panel
- Uses `useNearbyParcels(parcelId, 500)` to fetch

### 7.5 Spatial search UX (optional, defer to Layer 3.1+)

- Draw-mode for a rectangle on the map → user draws a bbox → fetch
  parcels in it
- Not in scope for Layer 3 MVP; the viewport-based approach is sufficient

---

## 8. Performance Strategy

| Concern | Strategy |
|---|---|
| **Viewport filtering** | Use PostGIS `ST_Intersects(geometry, ST_MakeEnvelope(...))` — GiST-accelerated, returns only visible parcels |
| **Debounce moveend** | 300ms debounce prevents refetch storms during drag/zoom |
| **Abort stale requests** | `useApi` already uses `AbortController`; the bbox hook reuses this |
| **Avoid recreating Mapbox source** | Existing `ParcelLayer` already calls `source.setData()` instead of re-adding the source — preserved |
| **Avoid map reinit** | `MapCanvas` already guards with `if (mapRef.current) return` — preserved |
| **Server-side aggregation** | `GET /parcels/stats` uses SQL `SUM/COUNT` — no client-side loop over thousands of rows |
| **Server-side centroid** | `ST_PointOnSurface` is computed in the DB; one short round-trip per parcel selection (cached client-side) |
| **Nearby search** | `ST_DWithin` is GiST-accelerated — sub-ms for 336 parcels, scales to millions |
| **Result cap** | All endpoints keep `limit` with default 100, max 1000 |
| **Geometry simplification** | DEFERRED — at 336 parcels with simple squares, not needed. Layer 3.1+ can add `ST_Simplify(geometry, :tolerance)` based on zoom |
| **Client cache** | `useRef` for centroid cache; `useApi`'s existing per-path cache for stats |

---

## 9. Files to Create

### 9.1 Backend (5 new files)

1. `backend/app/api/v1/endpoints/gis.py` — new GIS endpoints (centroid, nearby, stats)
2. `backend/app/schemas/gis.py` — `ParcelCentroid`, `ParcelStats`, `ParcelStatsBucket`, `NearbyParcel`
3. `backend/tests/test_layer3_gis.py` — tests for the 4 endpoint behaviours
4. `backend/tests/test_layer3_gis_integration.py` — SQLite-mirror FK/integration tests (mirrors the Layer 1 pattern)
5. (No new migration file — no schema changes needed)

### 9.2 Frontend (7 new files)

1. `frontend/src/hooks/useParcelsInBbox.ts` — viewport-aware parcel fetch
2. `frontend/src/hooks/useParcelStats.ts` — stats fetch
3. `frontend/src/hooks/useNearbyParcels.ts` — nearby fetch
4. `frontend/src/components/map/MapViewport.tsx` — headless `moveend` listener
5. `frontend/src/components/map/NearbyParcelLayer.tsx` — nearby visualization
6. `frontend/src/components/panels/ParcelStatsPanel.tsx` — viewport stats display
7. `frontend/src/components/panels/sections/NearbySection.tsx` — nearby section in detail panel

### 9.3 Docs (1 new file)

1. `docs/LAYER3_GIS_DESIGN.md` — this document

---

## 10. Files to Modify

### 10.1 Backend (3 files — all additive)

1. `backend/app/api/v1/endpoints/parcels.py` — extend `read_parcels()` with
   `west/south/east/north/project_id` query params
2. `backend/app/schemas/parcel.py` — add `ParcelCentroid`, `ParcelStats`,
   `ParcelStatsBucket` schemas (or import from new `schemas/gis.py`)
3. `backend/app/api/v1/api.py` — register the new `gis` router

### 10.2 Frontend (7 files — all non-breaking)

1. `frontend/src/components/store/UIContext.tsx` — add `mapBbox`,
   `setMapBbox`, `nearbyRadiusMeters`, `setNearbyRadiusMeters`,
   `showNearby`, `setShowNearby`
2. `frontend/src/app/command-center/page.tsx` — replace single
   `useApi<Parcel[]>("/parcels/", { limit: 1000 })` with
   `useParcelsInBbox(ui.mapBbox, ui.selectedProjectId)`; render
   `<MapViewport />`; render `<NearbyParcelLayer />` when `showNearby`
   is true
3. `frontend/src/components/map/ParcelLayer.tsx` — no change required
   (already uses `source.setData()`); accepts the viewport-filtered
   parcels array
4. `frontend/src/components/map/ParcelPopup.tsx` — replace client-side
   `centroidOf()` with a fetch to `GET /parcels/{id}/centroid`; cache in
   `useRef`
5. `frontend/src/components/panels/OverviewPanel.tsx` — replace
   client-side aggregation with `useParcelStats()`
6. `frontend/src/components/shell/TopBar.tsx` — add project selector
   `<select>`
7. `frontend/src/components/panels/ParcelDetailPanel.tsx` — render
   `<NearbySection />` at the bottom
8. `frontend/src/types/api.ts` — add `ParcelCentroid`, `ParcelStats`,
   `ParcelStatsBucket`, `NearbyParcel` interfaces

---

## 11. Layer 3 Implementation Order

### Phase 3.0 — Backend GIS endpoints (no frontend changes yet)

1. Create `backend/app/schemas/gis.py` with the 3 new response schemas
2. Extend `backend/app/api/v1/endpoints/parcels.py` `read_parcels()` with
   bbox + project_id params
3. Create `backend/app/api/v1/endpoints/gis.py` with `centroid`,
   `nearby`, `stats` endpoints
4. Register the `gis` router in `backend/app/api/v1/api.py`
5. Write `backend/tests/test_layer3_gis.py` (mocked DB session, mirrors
   Layer 1 pattern)
6. Run `ruff check .` + `black --check .` + `pytest tests/`
7. Render `alembic upgrade head --sql` to confirm no migration needed

### Phase 3.1 — Frontend foundation

8. Add new types to `frontend/src/types/api.ts`
9. Extend `frontend/src/components/store/UIContext.tsx` with `mapBbox`,
   `nearbyRadiusMeters`, `showNearby`
10. Create `frontend/src/hooks/useParcelsInBbox.ts`
11. Create `frontend/src/hooks/useParcelStats.ts`
12. Create `frontend/src/hooks/useNearbyParcels.ts`

### Phase 3.2 — Map viewport integration

13. Create `frontend/src/components/map/MapViewport.tsx` (headless
    `moveend` listener, 300ms debounce)
14. Wire `<MapViewport />` into `app/command-center/page.tsx`
15. Replace the single `useApi<Parcel[]>("/parcels/", { limit: 1000 })`
    with `useParcelsInBbox(ui.mapBbox, ui.selectedProjectId)`
16. Verify the map updates on pan/zoom (manual smoke test)

### Phase 3.3 — Server-side centroid

17. Update `frontend/src/components/map/ParcelPopup.tsx` to fetch
    `GET /parcels/{id}/centroid` instead of client-side `centroidOf()`
18. Cache the result in a `useRef<Map<string, [number, number]>>`

### Phase 3.4 — Project filter

19. Add a `<select>` to `TopBar.tsx` for project switching
20. Wire the selected `project_id` into `useParcelsInBbox` and
    `useParcelStats`

### Phase 3.5 — Stats panel

21. Create `frontend/src/components/panels/ParcelStatsPanel.tsx`
22. Update `OverviewPanel.tsx` to use `useParcelStats()` instead of
    client-side aggregation

### Phase 3.6 — Nearby parcels

23. Create `frontend/src/components/map/NearbyParcelLayer.tsx` (separate
    source/layer with sky-blue outline)
24. Create `frontend/src/components/panels/sections/NearbySection.tsx`
    (renders in ParcelDetailPanel)
25. Add "Show nearby (500m)" toggle button to `ParcelDetailPanel.tsx`

### Phase 3.7 — Validation

26. `npx tsc --noEmit`
27. `npx next lint`
28. `npx next build`
29. Manual smoke: viewport filter, project filter, nearby, stats,
    centroid, deep-link
30. Backend regression: `pytest tests/` must still pass 148/148

### Phase 3.8 — Documentation

31. Write `docs/LAYER3_GIS_DESIGN.md` (this document)
32. Write `docs/LAYER3_IMPLEMENTATION_REPORT.md` after implementation

---

## 12. Summary

Layer 3 is a **purely additive** GIS layer that builds on the existing
PostGIS schema and Mapbox map. The key insight from the audit:

- **The GiST spatial index already exists** (Layer 0 created it via
  `Geometry("POLYGON", srid=4326)` auto-creating `idx_parcels_geometry`)
- **The GeoJSON serialization already works** (Layer 1 fix B5)
- **The Mapbox instance already persists** across view switches (Layer 2
  `MapProvider`)
- **The UI state already has `selectedParcelId`** (Layer 2 `UIContext`)

What's missing is **server-side spatial query capabilities** (bbox,
nearby, stats, centroid) and **frontend viewport awareness** (`moveend`
→ refetch).

### Total surface

| Category | Count |
|---|---|
| New backend files | 5 |
| New frontend files | 7 |
| New docs files | 1 |
| Backend files modified | 3 (additive) |
| Frontend files modified | 7 (non-breaking) |
| Database migrations | 0 |
| New dependencies | 0 |
| Breaking changes | 0 |

### Layer 3 respects all prior layers

- Layer 0 (Fable 5): preserved — no changes to the original `parcels` table
- Layer 1 (backend): preserved — existing 18 endpoints unchanged; new
  endpoints are additive
- Layer 2 (UI): preserved — existing components receive new data via
  hooks; no rewrite of the shell

---

**END OF LAYER 3 DESIGN DOCUMENT.**
Implementation has NOT started.
