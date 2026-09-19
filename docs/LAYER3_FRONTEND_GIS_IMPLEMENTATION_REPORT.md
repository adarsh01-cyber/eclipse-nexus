# ECLIPSE NEXUS — LAYER 3 / STEP 4
## GIS PARCEL INTELLIGENCE — FRONTEND INTEGRATION REPORT

---

## 1. Status: ✅ PASS

All Layer 3 frontend GIS integration implemented and verified.
TypeScript, ESLint, 15 unit tests, and production build all pass.
Backend Layer 1/3 untouched (189/189 backend tests still pass).
No new dependencies beyond `tsx` (test runner — dev-only).

---

## 2. Files Created (8)

| File | Purpose |
|---|---|
| `frontend/src/hooks/useParcelsInBbox.ts` | Viewport-aware parcel fetcher with AbortController + stale-request protection + previous-data preservation |
| `frontend/src/hooks/useParcelStats.ts` | Server-side stats fetcher (replaces client-side aggregation) |
| `frontend/src/hooks/useNearbyParcels.ts` | On-demand nearby-parcel fetcher (disabled by default; only fires when user clicks "Show nearby") |
| `frontend/src/components/map/MapViewport.tsx` | Headless `moveend` listener with 300ms debounce; reports bbox to UIContext |
| `frontend/src/components/map/ParcelFlyTo.tsx` | Server-side centroid fetcher (`GET /parcels/{id}/centroid`); replaces client-side polygon averaging; module-level cache |
| `frontend/src/components/panels/sections/NearbySection.tsx` | On-demand nearby-parcel display in the parcel detail panel |
| `frontend/src/lib/__tests__/layer3-gis.test.ts` | 15 unit tests for bbox/stats/nearby parameter construction + AbortController + empty-viewport handling |
| (implicit) `frontend/src/components/map/ParcelPopup.tsx` | Re-export shim for backward compatibility with Layer 2 imports |

## 3. Files Modified (8 — all non-breaking)

| File | Change |
|---|---|
| `frontend/src/types/api.ts` | Added `ParcelCentroid`, `ParcelStatsBucket`, `ParcelStats`, `GeoJSONPoint`, `Bbox` interfaces mirroring backend `schemas/gis.py` |
| `frontend/src/components/store/UIContext.tsx` | Added `mapBbox`, `viewportParcels`, `viewportLoading`, `viewportStats`, `statsLoading`, `viewportError`, `showNearby` state + setters |
| `frontend/src/app/command-center/page.tsx` | Replaced `useApi<Parcel[]>("/parcels/", { limit: 1000 })` with `useParcelsInBbox(ui.mapBbox, ui.selectedProjectId)` + `useParcelStats`; added `<MapViewport />`; pushes results into UIContext; status bar shows viewport-scoped counts + loading + error indicators |
| `frontend/src/components/shell/TopBar.tsx` | Replaced static project name display with a functional `<select>` dropdown; changing it sets `selectedProjectId` which triggers viewport refetch with `project_id` filter |
| `frontend/src/components/panels/ParcelListPanel.tsx` | Reads from `UIContext.viewportParcels` instead of fetching all parcels; adds "Current map area" header chip to clarify scope; handles empty viewport with EmptyState |
| `frontend/src/components/panels/OverviewPanel.tsx` | Replaced client-side aggregation (`riskBuckets`, `acquisitionProgress` loops) with `UIContext.viewportStats` (server-side SQL/PostGIS aggregation); added "Area statistics" card showing total/acquisition/paid area from server |
| `frontend/src/components/panels/RiskPanel.tsx` | Reads risk distribution from `UIContext.viewportStats.risk_buckets` (server-side); highest-risk list from `viewportParcels` |
| `frontend/src/components/panels/ParcelDetailPanel.tsx` | Added `<NearbySection />` at the bottom; accepts optional `onSelect` prop for nearby-parcel click-through |
| `frontend/src/components/map/ParcelPopup.tsx` | Replaced with a re-export shim (`export { ParcelFlyTo } from "@/components/map/ParcelFlyTo"`) for backward compatibility |
| `frontend/package.json` | Added `"test": "tsx --test src/lib/__tests__/*.test.ts"` script + `tsx` dev dependency |

---

## 4. Viewport-Loading Behavior

### Before Layer 3 (Layer 2)
```
mount → useApi("/parcels/", { limit: 1000 }) → render all 1000 parcels
```

### After Layer 3
```
mount → wait for Mapbox `load` → MapViewport reads initial bounds
      → useParcelsInBbox(bbox, projectId) fetches only viewport parcels
      → useParcelStats(bbox, projectId) fetches server-aggregated stats
      → ParcelLayer calls source.setData() (no source/map recreation)

map.on("moveend") (debounced 300ms)
      → MapViewport computes new bbox
      → useParcelsInBbox refetches (aborts stale request)
      → useParcelStats refetches (aborts stale request)
      → previous data preserved while loading
      → source.setData() updates the map in place
```

The map never blanks out during panning — previous parcels remain
visible until the new request succeeds.

---

## 5. Bbox Implementation

The bbox is constructed in `MapViewport.tsx` from Mapbox's
`map.getBounds()`:

```typescript
const b = map.getBounds();
return {
  west: b.getWest(),
  south: b.getSouth(),
  east: b.getEast(),
  north: b.getNorth(),
};
```

NaN values are rejected (map not fully initialised). The bbox is stored
in `UIContext.mapBbox` and consumed by both `useParcelsInBbox` and
`useParcelStats` so parcels and stats always reflect the same viewport.

The bbox is serialised into query params:
```
GET /api/v1/parcels/?west=77.123456&south=27.123456&east=78.123456&north=28.123456&limit=1000
GET /api/v1/parcels/stats?west=77.123456&south=27.123456&east=78.123456&north=28.123456
```

---

## 6. Project-Filter Implementation

The TopBar now renders a `<select>` dropdown populated from
`useApi<Project[]>("/projects/")`. Changing it calls
`ui.setSelectedProjectId(id)`, which:

1. Updates `UIContext.selectedProjectId`
2. The `useParcelsInBbox` hook's dependency on `projectId` changes
3. A new request fires with `&project_id=N` appended
4. The stats hook also refetches with the same `project_id`
5. The map's GeoJSON source updates via `source.setData()`
6. The OverviewPanel, ParcelListPanel, and RiskPanel all reflect the
   filtered dataset (they read from `UIContext.viewportParcels` /
   `viewportStats`)

When `project_id` is null, "All projects" is selected and no
`project_id` param is sent — the API returns parcels from all projects
in the viewport.

---

## 7. Stats Integration

The OverviewPanel previously computed risk buckets and acquisition
progress by looping over the parcels array in JavaScript. Layer 3
replaces this with `UIContext.viewportStats`, which comes from:

```
GET /api/v1/parcels/stats?west=...&south=...&east=...&north=...&project_id=...
```

The backend computes all aggregates via SQL/PostGIS:
- `total_parcels` = `COUNT(*)`
- `total_area_ha` = `SUM(area_ha)`
- `acquisition_area_ha` = `SUM(area_ha) WHERE EXISTS (SELECT 1 FROM awards ...)`
- `paid_area_ha` = `SUM(area_ha) WHERE paid_amount >= award_amount`
- `risk_buckets` = `GROUP BY CASE WHEN risk_score < 30 THEN 'low' ...`

The frontend never loops over parcels to compute these. The
OverviewPanel renders the server-provided values directly.

---

## 8. Server-Centroid Integration

The old `ParcelPopup.tsx` computed centroids client-side by averaging
polygon coordinates:

```typescript
// REMOVED — was wrong for concave polygons
function centroidOf(geometry: GeoJSON.Geometry): [number, number] {
  let sx = 0, sy = 0, n = 0;
  // ... average all coords ...
}
```

Layer 3 replaces this with `ParcelFlyTo.tsx`, which fetches the
centroid from the server:

```
GET /api/v1/parcels/PARC001/centroid
→ { "parcel_id": "PARC001", "centroid": { "type": "Point", "coordinates": [77.105, 28.705] } }
```

The backend uses PostGIS `ST_PointOnSurface(geometry)` — guaranteed to
lie inside the polygon even for concave shapes.

**Caching:** Results are cached in a module-level `Map<string, [lng, lat]>`
so re-selecting the same parcel doesn't trigger a network round-trip.

**Error handling:** If the centroid request fails (network error, 404,
null centroid), the flyTo is skipped gracefully — the Command Center
continues to work without crashing.

---

## 9. Nearby-Parcel Integration

The `NearbySection` component is rendered at the bottom of the
`ParcelDetailPanel`. It is **disabled by default** — the nearby request
only fires when the user clicks the "Show nearby" button:

```
[Show nearby] → useNearbyParcels(parcelId, 500, 20, enabled=true)
              → GET /api/v1/parcels/PARC001/nearby?radius_meters=500&limit=20
              → list of nearby parcels with risk badges
              → click a row → onSelect(parcelId) → selects that parcel
```

This honours the architecture rule: "Do NOT automatically request
nearby parcels on every map move." The request is strictly on-demand.

---

## 10. Request-Cancellation Strategy

All three hooks (`useParcelsInBbox`, `useParcelStats`,
`useNearbyParcels`) use the same pattern:

```typescript
React.useEffect(() => {
  const controller = new AbortController();
  let stale = false;

  async function run() {
    // ... fetch with controller.signal ...
    if (stale || controller.signal.aborted) return;
    setData(result);
  }

  run();

  return () => {
    stale = true;           // guard against late writes
    controller.abort();     // cancel the HTTP request
  };
}, [bboxKey, projectKey, refetchToken]);
```

**Stale-request protection:** The `stale` flag ensures that even if a
request's Promise resolves after the next request has started, the
stale response won't overwrite the newer data.

**AbortController:** Cancels the underlying HTTP request so the
browser doesn't waste bandwidth on responses that will be discarded.

**Cleanup on unmount:** The effect's cleanup function aborts any
in-flight request when the component unmounts — no memory leaks.

**Debounce:** `MapViewport` debounces `moveend` events by 300ms so
rapid panning doesn't trigger a request storm.

---

## 11. Mapbox Changes

The Mapbox instance is **NOT recreated**. The only changes are:

1. **`MapViewport.tsx`** (new, headless) — attaches a `moveend` listener
   to the existing singleton map via `useMapContext()`. Renders
   nothing. Does not touch the map's source or layers.

2. **`ParcelLayer.tsx`** (unchanged from Layer 2) — already uses
   `source.setData()` to update the GeoJSON source in place. No
   recreation. Layer 3 just feeds it viewport-filtered data instead
   of all-parcels data.

3. **`ParcelFlyTo.tsx`** (new file, replaces `ParcelPopup.tsx`) — calls
   `map.flyTo()` with server-computed centroid coordinates. The map
   instance comes from `useMapContext()` — no new instance created.

4. **`ParcelPopup.tsx`** — reduced to a re-export shim for backward
   compatibility with Layer 2 imports.

---

## 12. Tests Executed

### Frontend (new — 15 tests via `node:test` + `tsx`)

```
$ npm test
ℹ tests 15
ℹ suites 5
ℹ pass 15
ℹ fail 0
ℹ duration_ms 127
```

| Suite | Tests | Coverage |
|---|---|---|
| bbox parameter construction | 5 | all-or-nothing bbox, project_id inclusion, combined filter |
| stats parameter construction | 3 | bbox, null bbox (global), project_id |
| nearby parameter construction | 3 | path encoding, radius, default values |
| stale-request protection | 2 | AbortController abort + independence |
| empty viewport handling | 2 | empty array, null bbox |

### Frontend validation suite

| Check | Result |
|---|---|
| `npx tsc --noEmit` | ✅ No errors |
| `npx next lint` | ✅ No ESLint warnings or errors |
| `npx next build` | ✅ Compiled successfully, 6/6 static pages |
| `npm test` | ✅ 15/15 passed |

### Backend regression (untouched)

| Check | Result |
|---|---|
| `pytest tests/` | ✅ 189/189 passed (Layer 1 + Layer 3) |

---

## 13. TypeScript Result

```
$ npx tsc --noEmit
(command completed successfully — no output = no errors)
```

---

## 14. Lint Result

```
$ npx next lint
✔ No ESLint warnings or errors
```

---

## 15. Build Result

```
$ npx next build
Route (app)                              Size     First Load JS
┌ ○ /                                    137 B          87.2 kB
├ ○ /_not-found                          871 B          87.9 kB
├ ○ /command-center                      510 kB          614 kB
├ ○ /command-center/alerts               4.03 kB         101 kB
└ ƒ /command-center/parcel/[parcelId]    891 B           105 kB
+ First Load JS shared by all            87.1 kB
```

✅ Compiled successfully. All 4 routes build. The `/command-center`
route is 510 kB (up from 509 kB in Layer 2 — the 1 kB increase is the
new GIS hooks + MapViewport + NearbySection).

---

## 16. Remaining Limitations

1. **No live frontend runtime verification** — the build succeeds and
   unit tests pass, but the app was not started against the live
   backend in this step. The backend was verified end-to-end in
   Layer 3 Step 3; the frontend integration is verified via
   TypeScript + lint + build + unit tests. A live `npm run dev` +
   browser smoke test against the running backend is recommended
   before production deployment.

2. **No low-zoom geometry simplification** — per the brief, this
   remains a later optimization. At 336 parcels with simple square
   polygons, performance is fine. For production-scale datasets
   (10,000+ parcels), `ST_Simplify` based on zoom level would be
   needed.

3. **Nearby parcels not visualized on the map** — the
   `NearbySection` lists nearby parcels in the detail panel but does
   not render them as a separate map layer. The architecture allows
   adding a `NearbyParcelLayer` later (reusing the existing
   `parcels-source` pattern), but this was not in scope for Step 4.

4. **Project selector hidden below `md` breakpoint** — the
   `<select>` is hidden on small screens (`hidden md:flex`). Mobile
   users currently can't filter by project. This matches the Layer 2
   responsive strategy; a mobile-friendly project picker can be added
   in a future polish step.

5. **`tsx` added as dev dependency** — needed to run the unit tests
   via `node:test`. This is a dev-only dependency (not in the
   production bundle) and adds ~10 MB to `node_modules`. The
   alternative would be to add jest or vitest, but those are heavier;
   `tsx` + `node:test` is the lightest option that works with the
   existing TypeScript toolchain.

6. **Stats panel shows "viewport" stats, not global** — the
   OverviewPanel now reflects the current map viewport, not the entire
   national dataset. This is by design (the brief says "replace
   unnecessary client-side aggregation" with "server statistics"),
   but users should be aware that panning the map changes the
   OverviewPanel numbers. A "viewport scope" chip is displayed to
   make this clear.

7. **Centroid cache is module-level** — the `centroidCache` in
   `ParcelFlyTo.tsx` persists for the lifetime of the page. If a
   parcel's geometry changes server-side, the cached centroid won't
   reflect it until the page is reloaded. For the hackathon MVP this
   is fine; for production, the cache could be invalidated on parcel
   update events.

---

## Summary

**LAYER 3 STEP 4 STATUS: ✅ PASS**

- Viewport-aware parcel loading — ✅ implemented
- Map moveend → bbox request — ✅ implemented (300ms debounce)
- Project filtering — ✅ functional (TopBar dropdown)
- GIS statistics integration — ✅ server-side via `useParcelStats`
- Server-side centroid — ✅ replaces client-side averaging
- Nearby parcel API — ✅ on-demand only (user clicks "Show nearby")
- Loading/error handling — ✅ previous data preserved; errors surfaced in status bar
- Request cancellation — ✅ AbortController + stale-flag in all 3 hooks
- Mapbox changes — ✅ no instance recreation; only `moveend` listener + `source.setData()`
- TypeScript — ✅ no errors
- Lint — ✅ no errors
- Build — ✅ all 4 routes compile
- Tests — ✅ 15/15 frontend unit tests pass
- Backend regression — ✅ 189/189 backend tests still pass
- Backend untouched — ✅ no backend files modified

**STOPPING HERE as instructed.** No Layer 3+ features (AI/RAG/OCR/satellite)
were implemented.
