# ECLIPSE NEXUS — LAYER 2 UI ARCHITECTURE

> Status: **PLAN ONLY** — no UI code has been written.
> Layer 1 (backend) is QA-passed: 14 tables, 18 endpoints, 336 seed records, 184/184 checks passing.

This document is the authoritative reference for implementing the Layer 2
Command Center UI. It must be read end-to-end before writing any code.

---

## 1. Current Frontend Inventory

### Files that exist today

| File | Purpose | Layer | Disposition |
|---|---|---|---|
| `frontend/src/app/layout.tsx` | Root layout, Inter font, metadata | Layer 0 | **REUSE** (extend metadata) |
| `frontend/src/app/page.tsx` | Bare Mapbox map, full-screen | Layer 0 | **REPLACE** (becomes `/` redirect → `/command-center`) |
| `frontend/src/app/globals.css` | Tailwind directives only | Layer 0 | **EXTEND** (add CSS variables) |
| `frontend/tailwind.config.js` | Content glob `./src/**/*` (correct) | Layer 1 fix | **EXTEND** (add command-center tokens) |
| `frontend/tsconfig.json` | Strict TS, bundler resolution | Layer 0 | **REUSE** (add `@/*` path alias) |
| `frontend/next.config.js` | Strict mode, mapbox image domain | Layer 0 | **REUSE** (add `rewrites()` for `/api/*`) |
| `frontend/.eslintrc.json` | `next/core-web-vitals` | Layer 1 | **REUSE** |
| `frontend/package.json` | Next 14.2.3, React 18.3, mapbox-gl 3.4, lucide-react, tailwindcss-animate | Layer 0 | **EXTEND** (no new deps) |

### What does NOT exist (must be created)

- No `lib/` directory — no API client, no types, no utilities
- No `components/` directory — no reusable UI primitives
- No `hooks/` directory — no data-fetching hooks
- No `store/` directory — no client state management
- No route segments beyond `/`
- No TypeScript types mirroring backend Pydantic schemas

### Available dependencies (already installed, no new installs needed)

| Dependency | Version | Used for |
|---|---|---|
| `mapbox-gl` | ^3.4.0 | Map (existing Layer 0 usage) |
| `lucide-react` | ^0.344.0 | Icons (in deps, currently unused) |
| `clsx` | ^2.1.0 | Class composition in `cn()` |
| `tailwind-merge` | ^2.2.2 | Tailwind class conflict resolution in `cn()` |
| `class-variance-authority` | ^0.7.0 | Component variants (Button, Badge) |
| `@radix-ui/react-slot` | ^1.0.2 | Composition (Button asChild pattern) |
| `tailwindcss-animate` | ^1.0.7 | Subtle 150ms fade for skeleton→content |

**Verdict: the dependency stack is sufficient. No new packages need to be installed.**

---

## 2. Page Structure

The Command Center uses Next.js App Router with route segments. Each segment
is a deliberate "view" the officer can switch between without losing the
map context.

```
/                                    → redirect to /command-center
/command-center                      → main shell (map + sidebar + topbar)
/command-center/parcel/[parcelId]   → deep-link to a selected parcel
/command-center/alerts               → alert center full page (optional)
```

### Layout topology (single-page shell, view-switched)

The Command Center is a **single persistent shell** with three regions:

```
┌─────────────────────────────────────────────────────────────────┐
│  TOPBAR (h-14)                                                   │
│  [logo] [project selector] [search]    [alerts] [user]           │
├──────────┬──────────────────────────────────────────┬───────────┤
│          │                                          │           │
│  LEFT    │              MAP CANVAS                  │  RIGHT    │
│  NAV     │           (mapbox-gl)                   │  DETAIL   │
│  (w-16)  │                                          │  PANEL    │
│          │                                          │ (w-96)    │
│  [icon]  │                                          │           │
│  [icon]  │                                          │  Selected │
│  [icon]  │                                          │  Parcel,  │
│  [icon]  │                                          │  Risk,    │
│          │                                          │  Litig.,  │
│          │                                          │  Encumb., │
│          │                                          │  Award,   │
│          │                                          │  Actions  │
│          │                                          │           │
├──────────┴──────────────────────────────────────────┴───────────┤
│  STATUSBAR (h-8) — counts, last-sync, server status             │
└─────────────────────────────────────────────────────────────────┘
```

### Views (left-nav switches the RIGHT panel content; map stays put)

| View | Left-nav icon | Right panel content | Default |
|---|---|---|---|
| **Overview** | `LayoutGrid` | National/Project KPIs, project progress bars, risk distribution | ✅ default on load |
| **Parcels** | `Map` | Search + filterable parcel list (clicking flies map to parcel) | |
| **Risk** | `ShieldAlert` | Risk distribution histogram, top-10 riskiest parcels, risk-level tiles | |
| **Alerts** | `Bell` | Alert list with severity filter + acknowledge action | |

When a parcel is selected (via map click, list click, or deep-link), the
**right panel automatically switches to "Parcel Details" mode** regardless of
the current view, with a back-button to return to the previous view.

### Note on Actions view (Risk 6 — see §9)

A global "Actions" view is **deferred**. There is no top-level
`GET /officer-actions` endpoint, and fanning out per parcel would be
expensive. Officer actions are only shown within the Parcel Detail panel
(per-parcel). This honors the principle "no decorative UI that has no
functional purpose."

---

## 3. Component Tree

### App-router files

```
app/
├── layout.tsx                          [REUSE — extend metadata]
├── page.tsx                             [REPLACE — redirect to /command-center]
├── globals.css                          [EXTEND — add CSS variables]
└── command-center/
    ├── layout.tsx                       [NEW — CommandCenterShell wrapper]
    ├── page.tsx                         [NEW — Overview view]
    ├── parcel/
    │   └── [parcelId]/
    │       └── page.tsx                  [NEW — deep-link to selected parcel]
    ├── alerts/
    │   └── page.tsx                      [NEW — alert center full page]
    └── loading.tsx                      [NEW — Suspense fallback]
```

### Component tree (all under `src/components/`)

```
components/
├── shell/
│   ├── CommandCenterShell.tsx           [NEW — the 3-region layout]
│   ├── TopBar.tsx                       [NEW — project selector, search, alerts]
│   ├── LeftNav.tsx                      [NEW — view switcher icons]
│   ├── StatusBar.tsx                    [NEW — bottom counts/status]
│   └── MapCanvas.tsx                    [NEW — wraps mapbox-gl, manages lifecycle]
│
├── map/
│   ├── MapProvider.tsx                  [NEW — React context for the mapbox instance]
│   ├── ParcelLayer.tsx                 [NEW — renders parcels as GeoJSON source+fill]
│   ├── ParcelPopup.tsx                 [NEW — hover/click popup]
│   ├── MapLegend.tsx                   [NEW — risk color legend]
│   └── useMap.ts                       [NEW — hook to access map instance]
│
├── panels/
│   ├── OverviewPanel.tsx               [NEW — KPIs + project progress]
│   ├── ParcelListPanel.tsx            [NEW — searchable parcel list]
│   ├── RiskPanel.tsx                  [NEW — risk distribution + top-10]
│   ├── AlertPanel.tsx                 [NEW — alert list + ack action]
│   ├── ParcelDetailPanel.tsx          [NEW — selected parcel full details]
│   └── sections/
│       ├── ParcelHeader.tsx           [NEW — id, area, owner, risk badge]
│       ├── RiskSection.tsx            [NEW — risk assessments list]
│       ├── LitigationSection.tsx      [NEW — litigation cases]
│       ├── EncumbranceSection.tsx     [NEW — encumbrances]
│       ├── CompensationSection.tsx    [NEW — awards + payments]
│       ├── DocumentsSection.tsx       [NEW — document list]
│       └── ActionsSection.tsx         [NEW — officer actions for this parcel]
│
├── ui/                                  [NEW — design-system primitives]
│   ├── Card.tsx                         [NEW — surface container]
│   ├── Badge.tsx                        [NEW — risk level / status pill]
│   ├── Stat.tsx                         [NEW — KPI number + label]
│   ├── ProgressBar.tsx                  [NEW — project budget / acquisition progress]
│   ├── EmptyState.tsx                  [NEW — "no data" placeholder]
│   ├── ErrorState.tsx                  [NEW — fetch error placeholder]
│   ├── Skeleton.tsx                     [NEW — loading skeleton]
│   ├── Button.tsx                       [NEW — using CVA + Radix Slot]
│   └── cn.ts                            [NEW — clsx + tailwind-merge helper]
│
└── data/
    ├── ApiStatus.tsx                    [NEW — backend health pill in statusbar]
    └── RiskBadge.tsx                    [NEW — risk score → color + label]
```

### Total: 31 new component files, 0 third-party UI kit additions

---

## 4. API Integration Plan

### Base URL strategy

- **In browser**: requests go to `/api/v1/*` (relative)
- **Next.js `rewrites()` in `next.config.js`**: proxies `/api/v1/*` →
  `http://localhost:8000/api/v1/*` (so the browser code is identical in
  dev and prod; CORS is already configured for `http://localhost:3000`
  from Layer 1 fix B8)

### API client (`src/lib/api.ts`)

A thin `fetch` wrapper with:

- Typed response generics matching backend Pydantic schemas
- `URLSearchParams` builder for query params
- Error normalizer (404 → `null`, 422 → throw validation error, 5xx → throw)
- No global state — each hook owns its own request

```typescript
// src/lib/api.ts
export async function apiGet<T>(path: string, params?: Record<string, string | number | boolean | undefined>): Promise<T>
export async function apiPost<T>(path: string, body: unknown): Promise<T>
export async function apiPatch<T>(path: string, body: unknown): Promise<T>
```

### Type definitions (`src/types/api.ts`)

TypeScript interfaces that mirror the backend Pydantic response schemas 1:1.
**No code generation** — hand-written to keep the dependency surface
minimal and match the field optionality (`?`) exactly:

```typescript
export interface Parcel {
  id: number;
  parcel_id: string;
  project_id: number | null;
  owner_name: string | null;
  area_ha: number | null;
  geometry: GeoJSON.Feature | null;  // already GeoJSON on the wire
  risk_score: number | null;
  // ...all 18 fields
  created_at: string | null;
  updated_at: string | null;
}

export interface Project { ... }
export interface Alert { ... }
export interface Award { ... }
export interface Payment { ... }
export interface LitigationCase { ... }
export interface Encumbrance { ... }
export interface RiskAssessment { ... }
export interface Document { ... }
export interface OfficerAction { ... }
export interface Owner { ... }
export interface Mutation { ... }
```

### Endpoint → view mapping

| View | Endpoints called | When |
|---|---|---|
| Overview | `GET /projects`, `GET /parcels?limit=1000`, `GET /alerts?acknowledged=false` | on mount |
| Parcels | `GET /parcels?skip=0&limit=100` (paginated) | on view open |
| Risk | `GET /parcels?limit=1000` (client-side bucketing for histogram) | on view open |
| Alerts | `GET /alerts?severity=...&acknowledged=...` | on view open, on filter change |
| Parcel Detail | `GET /parcels/{id}` + 6 nested calls (`litigation`, `encumbrances`, `awards`, `risk`, `documents`, `actions`) + `GET /awards/{id}/payments` per award | on parcel select (parallel `Promise.all`) |

### Data-fetching strategy

- **No React Query / SWR** — adds a dependency and the data volume is small
  (max ~1000 parcels, ~36 alerts). Hand-rolled hooks with `useEffect` +
  `AbortController` are sufficient and match the "no unnecessary complexity"
  UI principle.

- Custom hook pattern:

```typescript
// src/hooks/useApi.ts
export function useApi<T>(path: string | null, params?): {
  data: T | null;
  loading: boolean;
  error: Error | null;
  refetch: () => void;
}
```

- For the Parcel Detail panel's parallel calls, use a dedicated hook:

```typescript
// src/hooks/useParcelDetail.ts
export function useParcelDetail(parcelId: string | null): {
  parcel: Parcel | null;
  litigation: LitigationCase[];
  encumbrances: Encumbrance[];
  awards: Award[];
  payments: Payment[];           // flattened from all awards
  risk: RiskAssessment[];
  documents: Document[];
  actions: OfficerAction[];
  loading: boolean;
  error: Error | null;
}
```

---

## 5. Map Integration Plan

### Architecture

The Mapbox instance is owned by a single React context (`MapProvider`) so
any component (parcel list, search, parcel detail) can call
`flyTo(parcelId)` without prop-drilling. The map **does not unmount** when
switching views — only the right panel content changes.

### Map lifecycle

1. `MapCanvas` mounts inside `CommandCenterShell` (always present)
2. On `useEffect`, instantiate `new mapboxgl.Map({...})` with
   `style: mapbox://styles/mapbox/light-v11` (matches the existing Layer 0
   page; light theme requirement satisfied)
3. Store the instance in a `useRef` and expose via `MapContext`
4. On unmount, call `map.remove()` (existing cleanup pattern preserved)

### Parcel rendering

- Source: `parcels-source` (GeoJSON FeatureCollection built from
  `GET /parcels` response)
- Layer 1: `parcels-fill` — `fill` layer, color driven by `risk_score`
  via `case`/`interpolate` expression
  - 0-29 → green `#10b981` (low)
  - 30-59 → amber `#f59e0b` (medium)
  - 60-84 → orange `#f97316` (high)
  - 85-100 → red `#ef4444` (critical)
- Layer 2: `parcels-line` — `line` layer, dark slate outline, 1px
- Layer 3: `parcels-highlight` — `fill` layer for the selected parcel,
  semi-transparent blue, opacity 0.4 — only the selected feature passes
  the filter
- Popup: `ParcelPopup` component renders on `mouseenter`/`click` showing
  parcel_id, owner, risk badge

### Interactions

| Event | Action |
|---|---|
| `click` on parcel feature | Set `selectedParcelId` in store → right panel switches to detail view → `flyTo` center |
| `mouseenter` on parcel feature | Show `ParcelPopup`, change cursor to `pointer` |
| `mouseleave` | Hide popup, restore cursor |
| External `selectParcel(parcelId)` call (from list/search) | `setFilter('parcels-highlight', ['==', 'parcel_id', parcelId])` + `map.flyTo({center, zoom: 14})` |

### Token

`NEXT_PUBLIC_MAPBOX_TOKEN` env var (already used by Layer 0 page.tsx).
If missing, render a `MapError` placeholder with instructions — do NOT
crash the shell.

### Performance

- Initial load fetches up to 1000 parcels (Layer 1 seed has 18; production
  limit will be tuned)
- Use `map.addSource` once, then `setData()` on subsequent fetches to
  avoid recreating layers
- No WebGL2 / terrain / 3D — keep the map light per "no unnecessary
  animations"

---

## 6. State / Data-Flow Plan

### State layers (smallest sufficient surface)

```
┌───────────────────────────────────────────────────────────┐
│  Layer A: SERVER STATE (FastAPI + Postgres)                │
│  Authoritative data — read via fetch hooks                 │
└───────────────────────────────────────────────────────────┘
                            │
                            ▼
┌───────────────────────────────────────────────────────────┐
│  Layer B: CLIENT FETCH CACHE (per-hook useRef)             │
│  Each hook owns its data; no global cache.                 │
│  Re-fetch on key change (e.g. selectedParcelId).           │
└───────────────────────────────────────────────────────────┘
                            │
                            ▼
┌───────────────────────────────────────────────────────────┐
│  Layer C: UI STATE (React Context, no reducer)             │
│  • selectedProjectId: number | null                       │
│  • selectedParcelId: string | null                        │
│  • activeView: 'overview' | 'parcels' | 'risk' | 'alerts' │
│  • alertFilters: { severity?, acknowledged? }              │
└───────────────────────────────────────────────────────────┘
                            │
                            ▼
┌───────────────────────────────────────────────────────────┐
│  Layer D: MAP STATE (MapContext)                           │
│  Exposes map instance + flyTo() + setHighlight()           │
└───────────────────────────────────────────────────────────┘
```

### No Redux, no Zustand, no Jotai

- The total UI state is 5-6 primitive values — `React Context` is
  sufficient
- No need for optimistic updates (the only mutation in scope is
  `PATCH /alerts/{id}` to acknowledge — straightforward refetch on success)
- No need for time-travel debugging (hackathon-grade UI)

### Data flow example: user clicks a parcel on the map

```
1. MapCanvas receives mapbox 'click' event
2. MapCanvas reads feature.parcel_id from event.features[0]
3. MapCanvas calls useUIStore().setSelectedParcelId(parcelId)
4. CommandCenterShell re-renders; ParcelDetailPanel mounts
5. ParcelDetailPanel calls useParcelDetail(parcelId)
6. useParcelDetail fires 7 parallel fetches (parcel + 6 children)
7. As each fetch resolves, panel sections populate (skeletons disappear)
8. MapCanvas's useEffect on selectedParcelId updates the highlight filter + flyTo
```

### Data flow example: user acknowledges an alert

```
1. AlertPanel renders alert with "Acknowledge" Button
2. Button onClick → apiPatch(`/alerts/${id}`, { acknowledged: true })
3. On 200 → refetch alerts list (useApi's refetch())
4. List re-renders without that alert (if filter is acknowledged=false)
5. Statusbar alert count updates (separate useApi hook refetches)
```

---

## 7. Files to Create (38 total)

### App-router files (5)

- `frontend/src/app/page.tsx` — **REPLACE** with `redirect('/command-center')`
- `frontend/src/app/command-center/layout.tsx` — shell wrapper
- `frontend/src/app/command-center/page.tsx` — Overview view
- `frontend/src/app/command-center/parcel/[parcelId]/page.tsx` — deep-link
- `frontend/src/app/command-center/alerts/page.tsx` — alert center full page

### Shell components (5)

- `frontend/src/components/shell/CommandCenterShell.tsx`
- `frontend/src/components/shell/TopBar.tsx`
- `frontend/src/components/shell/LeftNav.tsx`
- `frontend/src/components/shell/StatusBar.tsx`
- `frontend/src/components/shell/MapCanvas.tsx`

### Map components (5)

- `frontend/src/components/map/MapProvider.tsx`
- `frontend/src/components/map/ParcelLayer.tsx`
- `frontend/src/components/map/ParcelPopup.tsx`
- `frontend/src/components/map/MapLegend.tsx`
- `frontend/src/components/map/useMap.ts`

### Panel components (6 + 7 sections)

- `frontend/src/components/panels/OverviewPanel.tsx`
- `frontend/src/components/panels/ParcelListPanel.tsx`
- `frontend/src/components/panels/RiskPanel.tsx`
- `frontend/src/components/panels/AlertPanel.tsx`
- `frontend/src/components/panels/ParcelDetailPanel.tsx`
- `frontend/src/components/panels/sections/ParcelHeader.tsx`
- `frontend/src/components/panels/sections/RiskSection.tsx`
- `frontend/src/components/panels/sections/LitigationSection.tsx`
- `frontend/src/components/panels/sections/EncumbranceSection.tsx`
- `frontend/src/components/panels/sections/CompensationSection.tsx`
- `frontend/src/components/panels/sections/DocumentsSection.tsx`
- `frontend/src/components/panels/sections/ActionsSection.tsx`

### UI primitives (9)

- `frontend/src/components/ui/cn.ts`
- `frontend/src/components/ui/Card.tsx`
- `frontend/src/components/ui/Badge.tsx`
- `frontend/src/components/ui/Stat.tsx`
- `frontend/src/components/ui/ProgressBar.tsx`
- `frontend/src/components/ui/EmptyState.tsx`
- `frontend/src/components/ui/ErrorState.tsx`
- `frontend/src/components/ui/Skeleton.tsx`
- `frontend/src/components/ui/Button.tsx`

### Data + state (5)

- `frontend/src/components/data/ApiStatus.tsx`
- `frontend/src/components/data/RiskBadge.tsx`
- `frontend/src/lib/api.ts`
- `frontend/src/types/api.ts`
- `frontend/src/store/UIContext.tsx`

### Hooks (2)

- `frontend/src/hooks/useApi.ts`
- `frontend/src/hooks/useParcelDetail.ts`

---

## 8. Files to Modify (4)

| File | Change | Risk |
|---|---|---|
| `frontend/src/app/layout.tsx` | Update `<title>` to "Eclipse Nexus — Command Center"; keep Inter font; add `<html lang="en">` className with `bg-slate-50` | LOW — additive |
| `frontend/src/app/globals.css` | Add CSS variables for the command-center palette (slate/ink/amber/red/emerald) at `:root`; keep existing `@tailwind` directives | LOW — additive |
| `frontend/tailwind.config.js` | Extend `theme.extend.colors` with `command` palette tokens (e.g. `command.bg`, `command.surface`, `command.border`, `command.ink`, `command.muted`); add `fontFamily.sans` fallback | LOW — additive |
| `frontend/next.config.js` | Add `rewrites()` to proxy `/api/v1/*` → `http://localhost:8000/api/v1/*` in dev; keep existing `images.domains` | LOW — additive, dev-only |

---

## 9. Risks / Conflicts with Existing Code

### Risk 1: Mapbox token availability
- **Issue**: If `NEXT_PUBLIC_MAPBOX_TOKEN` is not set, the current `page.tsx`
  silently returns (no UI). The Command Center cannot silently fail — the
  map is the centerpiece.
- **Mitigation**: `MapCanvas` will render a `MapError` placeholder with
  instructions if the token is missing, but the rest of the shell (TopBar,
  panels, statusbar) must still render so the officer can use the
  list/alerts/actions views.

### Risk 2: Existing `page.tsx` is a hard redirect
- **Issue**: Anyone with a bookmark to `/` will hit a redirect. This is a
  behavior change.
- **Mitigation**: Use Next.js `redirect()` (server-side, 307) so existing
  bookmarks land on `/command-center` cleanly. No SEO concern (internal app).

### Risk 3: Layer 0 parcel endpoint returns up to 1000 parcels by default
- **Issue**: `GET /api/v1/parcels/?limit=100` is the default, but the map
  needs all parcels to render. Calling `?limit=1000` could be slow if the
  DB grows.
- **Mitigation**: Initial implementation uses `?limit=1000` (sufficient for
  hackathon MVP with 336 seed records). Document this as a Layer 3 concern
  (server-side bbox filter via PostGIS `&&` operator).

### Risk 4: No `GET /parcels?project_id=X` filter
- **Issue**: The TopBar project selector would need to filter parcels by
  project, but the backend has no such query param.
- **Mitigation**: Filter client-side (the parcel list is small). Do NOT
  extend the backend in this step (the brief says "do not replace the
  existing architecture"). Document as a Layer 3 backend enhancement.

### Risk 5: No `GET /alerts?unacknowledged=true` shortcut
- **Issue**: The TopBar alerts badge wants a count of unacknowledged alerts.
  The existing endpoint supports `acknowledged=false`, which is fine — no
  conflict.
- **Mitigation**: Use the existing `GET /alerts?acknowledged=false&limit=1`
  to get a cheap count-like check, OR fetch all and count client-side.
  Either is fine for the data volume.

### Risk 6: No `GET /officer-actions` top-level endpoint — RESOLVED
- **Issue**: A global "Actions" view would want a timeline of officer
  actions across all parcels. The only endpoint is
  `GET /parcels/{id}/actions` (per-parcel).
- **Resolution**: **Skip the global Actions view**. Only show officer
  actions within the Parcel Detail panel (per-parcel). This honors the
  principle "no decorative UI that has no functional purpose." The left
  nav has 4 views (Overview, Parcels, Risk, Alerts) instead of 5.

### Risk 7: CORS already configured for `http://localhost:3000`
- **Issue**: None — this is a confirmed pass. Listed to confirm there's
  no conflict with the existing Layer 1 CORS fix.
- **Mitigation**: None needed.

### Risk 8: `tailwindcss-animate` is installed but the brief says "no unnecessary animations"
- **Issue**: Conflict between an installed dep and a UI principle.
- **Mitigation**: Use `tailwindcss-animate` only for the
  `animate-in fade-in` skeleton-to-content transition (one subtle 150ms
  fade). Everything else is static. This satisfies "no unnecessary
  animations" while using the dep that's already there.

### Risk 9: Strict TypeScript (`"strict": true` in tsconfig)
- **Issue**: All new code must be strict-mode clean, including null checks
  on every API response field (most are `T | null`).
- **Mitigation**: Hand-write types carefully; use `??` defaults in display
  components; run `npx tsc --noEmit` as a pre-commit check.

### Risk 10: React 18.3 + Next 14.2.3 (not latest)
- **Issue**: Next 14.2.3 has a documented security advisory (npm warns on
  install). Upgrading is out of scope for this step.
- **Mitigation**: Leave the version pinned. Document as a Layer 3 concern.

---

## 10. UI Principles (binding constraints for implementation)

These principles MUST be honored by every component. Any PR that violates
them must be rejected.

1. **Premium government command-center feel** — dense information, sober
   palette, no decorative chrome.
2. **Clean** — generous whitespace within cards; consistent 1px borders
   in `command.border` color.
3. **Professional** — Inter font throughout; no rounded-2xl bouncy
   corners; max rounded-md (6px).
4. **Information-dense but readable** — Stat KPIs use `text-2xl` numbers
   with `text-xs` labels; tables use `text-sm`; never below `text-xs`.
5. **Desktop-first** — designed for 1280×800 and above. Left-nav is
   `w-16` icons only; right panel is `w-96` (384px).
6. **Responsive** — below 1024px the right panel collapses to a drawer
   overlay; below 768px the map goes full-screen with a hamburger.
7. **Light theme only** — use Mapbox `light-v11` style; Tailwind
   `slate-50` background; no dark mode toggle.
8. **No unnecessary animations** — only the 150ms skeleton→content fade.
   No hover scales, no page transitions, no animated number counters.
9. **No fake AI output** — every word displayed in the UI must come from
   a real API response. No placeholder text like "AI suggests...".
10. **No decorative UI** — every component must have a functional
    purpose. If a component doesn't read or write data, it must not
    exist.

---

## 11. Implementation Order (suggested)

When implementation begins (NOT in this step), the suggested order is:

1. Foundation: `cn.ts`, `types/api.ts`, `lib/api.ts`, `next.config.js` rewrites
2. UI primitives: `Card`, `Badge`, `Stat`, `ProgressBar`, `Button`, `EmptyState`, `ErrorState`, `Skeleton`
3. Shell skeleton: `CommandCenterShell`, `TopBar`, `LeftNav`, `StatusBar` — empty panels
4. Map: `MapProvider`, `MapCanvas`, `ParcelLayer`, `ParcelPopup`, `MapLegend`, `useMap`
5. State: `UIContext`, `useApi`, `useParcelDetail`
6. Overview panel (full implementation)
7. Parcel list panel + map click → select
8. Parcel detail panel + 7 sections
9. Alerts panel + acknowledge flow
10. Risk panel
11. Deep-link route `/command-center/parcel/[parcelId]`
12. Polish: statusbar live counts, error states, empty states, loading skeletons

Each step should be independently verifiable via `npm run build` +
`npm run lint` + `npx tsc --noEmit`.

---

## Summary

The Layer 2 Command Center can be built entirely on the existing stack —
**no new dependencies, no backend changes, no breaking changes to Layer 0
or Layer 1**. The architecture is:

- **38 new files** organized into 6 clear layers (shell, map, panels, ui,
  lib, hooks, store, types)
- **4 modified files** (all additive)
- **0 deleted files** (the existing `page.tsx` is replaced, not deleted —
  its redirect preserves bookmark compatibility)
- **Single-page shell** with a persistent map and a switchable right panel
- **React Context** for the 5-6 UI state values (no Redux/Zustand)
- **Hand-rolled fetch hooks** (no React Query) — sufficient for the data
  volume
- **Mapbox via React Context** so any component can drive `flyTo` and
  highlights
- **Light theme** using Mapbox's `light-v11` style + Tailwind
  slate/amber/red/emerald palette
- **Government command-center feel** via dense, information-first panels
  with subtle 1px borders and no decorative chrome

The biggest risk is the missing top-level `/officer-actions` endpoint
(Risk 6), which is resolved by **only showing actions per-parcel** rather
than building a global timeline view. This stays within the existing API
surface and honors the "no decorative UI" principle.

---

**END OF ARCHITECTURE DOCUMENT.**
Implementation has NOT started.
