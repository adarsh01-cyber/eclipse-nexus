# ECLIPSE NEXUS — LAYER 5 / STEP 6
## EVIDENCE QUALITY UI INTEGRATION
## IMPLEMENTATION REPORT

---

## 1. Objective

Expose the deterministic Evidence Quality information created in
Layer 5 / Step 5 inside the existing Document Evidence UI.

```
DOCUMENT
   ↓
OCR
   ↓
EXTRACTION
   ↓
VALIDATION
   ↓
PERSISTED DOCUMENT EVIDENCE
   ↓
EVIDENCE QUALITY          ← Step 5 (backend)
   ↓
QUALITY UI                ← Step 6 (NEW)
```

RiskEngine remains completely separate. The frontend is a presentation
layer — it NEVER recomputes quality. All quality values come from the
backend Step 5 service.

---

## 2. Existing UI Inspected

### Files inspected

- `frontend/src/hooks/useEvidence.ts` — existing evidence hooks
  (`useParcelEvidence`, `useDocumentEvidence`,
  `useLatestDocumentEvidence`, `usePersistEvidence`). Used as the
  pattern reference for the new quality hooks.
- `frontend/src/types/api.ts` — existing TypeScript types. Extended
  (not rewritten) to add Step 5 quality types + UI label mappings.
- `frontend/src/components/panels/sections/EvidenceDetail.tsx` —
  existing evidence detail panel (Step 4). Extended with an optional
  `quality` prop + a new `EvidenceQualityPanel` subcomponent.
- `frontend/src/components/panels/sections/DocumentEvidenceSection.tsx`
  — existing parcel evidence section (Step 4). Extended with a
  parcel-level quality summary + quality-fetching detail wrapper.
- `frontend/src/components/panels/ParcelDetailPanel.tsx` — unchanged.
  Still renders `<DocumentEvidenceSection parcelId={p.id} />` between
  `<DocumentsSection>` and `<ActionsSection>`.
- `frontend/src/lib/privacy.ts` — `maskSensitive()` utility, reused
  unchanged.
- `frontend/src/lib/__tests__/layer5-evidence.test.ts` — existing
  Step 4 tests, used as the pattern reference.
- Backend Step 5 schemas (`evidence_quality.py`) — verified the exact
  wire shapes before writing TypeScript types.

### Architecture preserved

- The existing `ParcelDetailPanel` was NOT redesigned. The
  `DocumentEvidenceSection` continues to render in the same position.
- The existing `EvidenceDetail` component API is backward-compatible —
  all new props (`quality`, `qualityLoading`, `qualityError`,
  `onQualityRetry`) are OPTIONAL. Existing callers that don't pass
  them continue to work.
- The existing `useEvidence` hook module was extended, not replaced.
  The 4 original hooks are unchanged; 3 new quality hooks were
  appended.
- The premium command-center styling is reused. No new design system.
  No new UI kit components.

---

## 3. API Integration

### Backend endpoints used (existing — Step 5)

| Endpoint | Method | Purpose |
|---|---|---|
| `GET /api/v1/documents/{document_id}/evidence/latest/quality` | GET | latest quality snapshot for a document |
| `GET /api/v1/documents/{document_id}/evidence/{evidence_id}/quality` | GET | quality for a specific historical evidence |
| `GET /api/v1/parcels/{parcel_id}/evidence/quality` | GET | parcel-level quality aggregate |

No new backend endpoints. No backend code changes. Step 6 is purely
frontend.

### Backward compatibility

All existing Step 1-5 endpoints remain unchanged. The frontend Step 4
integration continues to work — the new quality panel is additive.

---

## 4. TypeScript Contracts

**File:** `frontend/src/types/api.ts` (extended)

Three new interfaces mirroring the Step 5 backend Pydantic schemas
field-for-field:

```typescript
export interface EvidenceQualityDimensions {
  confidence: number;       // 0.0..1.0
  validation: string;       // valid / invalid / incomplete / uncertain
  field_completeness: number;       // 0.0..1.0
  provenance_completeness: number;  // 0.0..1.0
}

export interface EvidenceQualitySnapshot {
  evidence_id: number;
  document_id: number;
  parcel_id: number;
  version: number;
  document_type: string;
  provider: string;
  extraction_version: string;
  quality: EvidenceQualityDimensions;
  quality_status: string;  // high / medium / low / insufficient
  assessed_at: string;
  validation_errors: string[];
}

export interface ParcelEvidenceQualitySummary {
  parcel_id: number;
  total_documents: number;
  documents_with_evidence: number;
  documents_valid: number;
  documents_incomplete: number;
  documents_uncertain: number;
  documents_invalid: number;
  average_confidence: number;
  quality_status_counts: Record<string, number>;
  documents: EvidenceQualitySnapshot[];
}
```

Plus three UI-only constant maps:

- `EVIDENCE_QUALITY_LABELS` — status → label (e.g. `"high"` → `"High Evidence Quality"`)
- `EVIDENCE_QUALITY_VARIANTS` — status → Badge variant (deliberately distinct from Layer 4 risk variants)
- `EVIDENCE_QUALITY_EXPLANATION` — the non-legal explanatory tooltip text

### Explicitly EXCLUDED fields

The TypeScript contracts contain NONE of: `risk_score`, `risk_level`,
`risk_assessment_id`, `statutory_recommendation`, `alert_type`,
`severity`, `extracted_text`, `fields`, `field_values`, `source_text`.

The contracts are EVIDENCE-ONLY.

---

## 5. Quality Hooks

**File:** `frontend/src/hooks/useEvidence.ts` (extended)

Three new hooks appended after the existing 4 hooks:

| Hook | Endpoint | Returns |
|---|---|---|
| `useLatestEvidenceQuality(documentId)` | `GET /documents/{id}/evidence/latest/quality` | `{ data, loading, error, refetch }` |
| `useEvidenceQuality(documentId, evidenceId)` | `GET /documents/{id}/evidence/{eid}/quality` | `{ data, loading, error, refetch }` |
| `useParcelEvidenceQuality(parcelId)` | `GET /parcels/{id}/evidence/quality` | `{ data, loading, error, refetch }` |

### Hook semantics (identical to existing `useEvidence` hooks)

- **AbortController** on every fetch — when `documentId`/`parcelId`
  changes mid-flight, the in-flight request is aborted.
- **Stale flag** + **controller.abort** — double protection against
  setting state after unmount.
- **`refetchToken` counter** — calling `refetch()` bumps the counter,
  triggering a fresh fetch.
- **404-safe** on `useLatestEvidenceQuality` and
  `useParcelEvidenceQuality` — 404 means "no evidence yet" (returns
  `null`), not an error.
- **No polling.** No interval. No window-focus refetch.
- **No new state-management library.** Just `useState` + `useEffect`
  + `AbortController`.

---

## 6. Evidence Quality Panel

**File:** `frontend/src/components/panels/sections/EvidenceDetail.tsx` (extended)

A new `EvidenceQualityPanel` subcomponent renders between the summary
header and the extracted fields list. It is invoked via the
`EvidenceDetail`'s new optional `quality` prop.

### Panel content

```
┌─────────────────────────────────────────┐
│ EVIDENCE QUALITY                        │
│                                         │
│ Quality        High Evidence Quality ⓘ  │
│                                         │
│ Confidence     95%   [██████████------] │
│ Fields         100% complete  [████████] │
│ Provenance     100% complete [████████] │
│ Validation     Validated                 │
│                                         │
│ Extraction: PDF Text                    │
│ Version: 5.3.0                          │
│ Quality assessed: Sep 18, 2026 10:00 AM │
└─────────────────────────────────────────┘
```

### States

| State | Behaviour |
|---|---|
| `quality === null && !loading && !error` | Render nothing (parent handles empty state) |
| `loading && !quality` | Skeleton placeholder |
| `error && !quality` | Inline amber "Evidence quality unavailable" + retry button. Rest of `EvidenceDetail` remains usable. |
| `quality` | Render the full panel |

### Explanation tooltip

A small `Info` icon with the explanatory text:

> "Evidence quality measures extraction confidence, field completeness,
> provenance completeness and deterministic validation status. It is
> not a legal validity determination or risk score."

The tooltip appears on hover (via the `title` attribute) and is
keyboard-accessible (the icon has an `aria-label`). The text is short
and non-legal, per the spec.

---

## 7. Quality Status Mapping

| Backend `quality_status` | UI label | Badge variant |
|---|---|---|
| `high` | `High Evidence Quality` | `low` (emerald) |
| `medium` | `Medium Evidence Quality` | `medium` (amber) |
| `low` | `Low Evidence Quality` | `high` (orange) |
| `insufficient` | `Insufficient Evidence Quality` | `neutral` (slate) |

### Why these names?

The 4 quality tiers intentionally use names distinct from Layer 4
risk levels (`low`/`medium`/`high`/`critical`):

- Layer 4 worst tier = `critical` (red)
- Layer 5 worst tier = `insufficient` (slate/neutral)

They cannot be confused. The badge variants are also deliberately
different — `insufficient` uses `neutral` (slate), NOT `critical`
(red), because "no evidence" is not "critical risk".

### Forbidden labels (verified by tests)

The quality labels NEVER contain: "Low Risk", "High Risk", "Safe",
"Dangerous", "Legally Valid", "Legally Invalid". Verified by
`TestRiskEngineIsolation::quality labels are NOT risk labels`.

---

## 8. Quality Dimensions

### Confidence

- Source: `quality.confidence` (0.0–1.0)
- Display: percentage (e.g. `95%`) + progress bar
- Bar tone: emerald (≥85%), amber (≥60%), slate (otherwise)
- The frontend does NOT recompute — reads the backend value directly

### Field Completeness

- Source: `quality.field_completeness` (0.0–1.0)
- Display: percentage + " complete" (e.g. `100% complete`)
- Bar tone: same thresholds as confidence
- The frontend does NOT recompute

### Provenance Completeness

- Source: `quality.provenance_completeness` (0.0–1.0)
- Display: percentage + " complete"
- Bar tone: same thresholds
- The frontend does NOT recompute

### Validation

- Source: `quality.validation` (raw string from backend)
- Display: mapped via `EVIDENCE_VALIDATION_LABELS`
  - `valid` → `Validated`
  - `invalid` → `Validation Issues`
  - `incomplete` → `Incomplete`
  - `uncertain` → `Uncertain`
- The frontend does NOT reinterpret the meaning

---

## 9. Parcel Quality Summary

**File:** `frontend/src/components/panels/sections/DocumentEvidenceSection.tsx` (extended)

A compact `ParcelQualitySummary` subcomponent renders at the top of
the `DocumentEvidenceSection`, before the document list.

### Summary content

```
┌────────────────────────────────────────────┐
│ 📊 DOCUMENT EVIDENCE QUALITY               │
│                                            │
│ 1 documents          1 with evidence      │
│ Validated: 1          Incomplete: 0       │
│ Uncertain: 0          Invalid: 0          │
│                                            │
│ Average extraction confidence: 95%         │
│                                            │
│ Quality: High: 1                           │
└────────────────────────────────────────────┘
```

### States

| State | Behaviour |
|---|---|
| `loading && !summary` | Skeleton placeholder |
| `!summary && !error` | Render nothing (legitimate empty state — absence of evidence is NOT low-quality evidence) |
| `error && !summary` | Inline amber "Evidence quality summary unavailable" + retry button |
| `summary` | Render the full summary |

### Empty state honesty

Per the spec: "absence of evidence is not equivalent to low-quality
evidence." When the parcel has documents but no evidence, the summary
returns `null` (404 from the backend → null in the hook). The UI does
NOT display "Low Quality" — it renders nothing, letting the document
cards' "No Evidence" badges speak for themselves.

---

## 10. Refresh Behavior

### After "Extract & Save"

When the user clicks "Extract & Save" (or "Re-extract & Save"):

1. `usePersistEvidence.persist(documentId)` → POST → creates a new
   evidence version.
2. On success, the `onPersisted` callback fires.
3. `onPersisted` calls BOTH `refetch()` (parcel evidence) AND
   `refetchQuality()` (parcel quality summary).
4. The `InlineEvidenceDetail` and `DocumentEvidenceDetail` components
   also call `qRefetch()` (latest quality for the document).
5. The new quality snapshot corresponds to the newly-created evidence
   version — no stale quality is displayed.

### No stale quality

The `useLatestEvidenceQuality(documentId)` hook fetches quality for
the LATEST evidence version. After a re-extraction, the hook's
`refetch()` is called, which re-queries the backend. The backend
returns the quality for the new highest-version evidence row. The
frontend never displays quality against a stale evidence version.

### Verification

`TestQualityRefreshAfterExtraction::DocumentEvidenceSection refreshes both evidence + quality after persist`
verifies that the source code calls both `refetch()` and
`refetchQuality()` in the `handlePersisted` callback.

---

## 11. Privacy Audit

### Source-level scan

Grepped `useEvidence.ts`, `EvidenceDetail.tsx`,
`DocumentEvidenceSection.tsx`, and `types/api.ts` for Aadhaar/PAN
patterns. Result: only matches are in `privacy.ts` (the masking
utility) and in docstring comments explaining the privacy rule.

### Snapshot content

The `EvidenceQualitySnapshot` deliberately EXCLUDES:
- `extracted_text` — may contain PII
- `fields` (raw field values) — may contain PII
- `source_text` snippets — may contain PII
- `field_values`

The snapshot contains only safe metadata: IDs, version, provider,
quality dimensions, quality_status, validation_errors (generic
strings), assessed_at.

### `government_id_present` handling

The quality snapshot does NOT even contain a `government_id_present`
field — that lives inside the evidence row's `fields` JSONB column,
which the quality contract deliberately excludes. The raw identifier
cannot leak through the quality UI.

### Live verification

`scripts/verify_layer5_step6_postgres.py` step 7 scans the full
quality snapshot JSON + parcel summary JSON for the 4 sensitive
patterns after a real extraction. **PASS** — no sensitive patterns in
any response.

### Frontend test coverage

`TestPrivacy::quality snapshot has no sensitive patterns`,
`TestPrivacy::parcel summary has no sensitive patterns`,
`TestPrivacy::quality contract deliberately excludes extracted_text + fields + source_text`,
and `TestPrivacy::the quality explanation text does NOT contain Aadhaar/PAN patterns`
all pass.

---

## 12. RiskEngine Isolation

### Source-level isolation

- `useEvidence.ts` quality hooks do NOT call `/risk/*` endpoints.
- `DocumentEvidenceSection.tsx` does NOT import `useRisk` or any
  risk component.
- `EvidenceDetail.tsx` does NOT import `useRisk` or any risk component.
- The string `"RiskEngine"` appears only in docstring comments
  explaining the architectural rule (verified by tests that strip
  comments before asserting).

### Contract-level isolation

The `EvidenceQualitySnapshot` and `ParcelEvidenceQualitySummary`
TypeScript interfaces explicitly exclude:
- `risk_score`, `risk_level`, `risk_assessment_id`
- `statutory_recommendation`
- `alert_type`, `severity`, `acknowledged`

### Label-level isolation

Quality labels (`High Evidence Quality`, `Medium Evidence Quality`,
`Low Evidence Quality`, `Insufficient Evidence Quality`) NEVER contain
the words "Risk", "Safe", "Dangerous", or "Legal". Verified by
`TestRiskEngineIsolation::quality labels are NOT risk labels`.

### Behavioural isolation

The quality hooks only call the Step 5 quality endpoints. They do
NOT call any `/risk/*` endpoint. The "Extract & Save" action calls
`POST /documents/{id}/evidence` — it does NOT call `/risk/assess` or
any other risk endpoint.

### Live PostgreSQL verification

`scripts/verify_layer5_step6_postgres.py` confirms:
- `risk_assessments` count: 55 → 55 (after quality UI ops)
- `alerts` count: 25 → 25
- `parcels.risk_score` (PARC001): 15 → 15
- `parcels.statutory_recommendation` (PARC001): unchanged (hash matches)

---

## 13. Accessibility

### Quality status is not color-only

Every quality status badge has BOTH a color (variant) AND a text label
(e.g. "High Evidence Quality"). None rely on color alone.

### Badges have text labels

The `EVIDENCE_QUALITY_LABELS` map provides a human-readable label for
every status. The badge renders the label, not just a colored dot.

### Progress bars have accessible labels

Every `ProgressBar` in the quality panel has a `label` prop (e.g.
`"Extraction confidence: 95%"`). The `ProgressBar` component sets
`role="progressbar"`, `aria-valuenow`, `aria-valuemin`,
`aria-valuemax`, and `aria-label`.

### Tooltips are keyboard accessible

The `Info` icon next to "Evidence quality" has an `aria-label`
("Evidence quality explanation"). The tooltip text is also exposed
via the `title` attribute on the badge and the icon span, so keyboard
users can access it via the browser's native title tooltip.

### Buttons have aria-labels

- The retry button in the error state has `aria-label="Retry loading
  evidence quality"`.
- The parcel summary retry button has `aria-label="Retry loading
  parcel evidence quality"`.

### Error states are accessible

The error state uses an amber-bordered box with the
`AlertTriangle`-equivalent `Info` icon + a text message + a retry
button. Never color-only.

### No icon-only critical actions

Every button has both an icon AND a text label. No icon-only buttons.

---

## 14. Responsive Behavior

### Narrow parcel detail panel

The quality panel uses:
- `flex-wrap` on the header row (badges wrap to the next line on
  narrow widths)
- `grid grid-cols-2 gap-x-3 gap-y-1` on the dimension rows (2 columns
  on wide, stacks gracefully on narrow)
- `flex-wrap` on the footer row (provider, version, assessed_at)

No horizontal overflow at any viewport width.

### Long provider names

The `EVIDENCE_PROVIDER_LABELS` map produces labels like
"Tesseract OCR", "Real OCR Unavailable". These are short enough to
fit in the footer row. The footer uses `flex-wrap` so a long label
wraps to the next line rather than overflowing.

### Long extraction versions

The `extraction_version` field is rendered verbatim (e.g. "5.3.0").
Even a longer version like "5.4.0-beta.1" fits comfortably in the
footer.

### Missing quality data

When `quality === null` (no evidence yet), the panel renders nothing.
The parent's empty state handles the no-evidence case. No broken UI.

---

## 15. Tests

**File:** `frontend/src/lib/__tests__/layer5-quality.test.ts` — **74 tests** covering all 22 required test groups:

| # | Test group | # tests | Status |
|---|---|---|---|
| 1 | quality type contract | 4 | ✅ |
| 2 | high quality rendering | 2 | ✅ |
| 3 | medium quality rendering | 2 | ✅ |
| 4 | low quality rendering | 2 | ✅ |
| 5 | insufficient quality rendering | 2 | ✅ |
| 6 | confidence percentage | 4 | ✅ |
| 7 | field completeness percentage | 4 | ✅ |
| 8 | provenance completeness percentage | 4 | ✅ |
| 9 | validation mapping | 5 | ✅ |
| 10 | provider mapping | 7 | ✅ |
| 11 | extraction version | 3 | ✅ |
| 12 | assessed_at rendering | 3 | ✅ |
| 13 | parcel quality summary | 4 | ✅ |
| 14 | no evidence state | 2 | ✅ |
| 15 | quality API error | 2 | ✅ |
| 16 | quality retry | 2 | ✅ |
| 17 | quality refresh after extraction | 2 | ✅ |
| 18 | latest evidence/quality consistency | 2 | ✅ |
| 19 | privacy | 4 | ✅ |
| 20 | RiskEngine isolation | 5 | ✅ |
| 21 | no frontend quality calculation | 5 | ✅ |
| 22 | existing EvidenceDetail compatibility | 4 | ✅ |

Plus bonus tests for the mapping helpers, bringing the total to 74.

### Existing tests untouched

- Layer 3 frontend tests: 8 — still pass.
- Layer 4 frontend tests: 25 — still pass.
- Layer 5 Step 4 frontend tests: 84 — still pass.

---

## 16. Backend Regression

```
Backend pytest:  576 passed   (no backend changes in Step 6)
mypy:            Success: no issues found in 71 source files
black --check:   All done — 97 files unchanged
```

Step 6 is purely frontend. No backend code was modified.

RiskEngine, RiskAssessment, Alert, AuditLog, Document,
DocumentEvidence, EvidenceQualityService, evidence_quality.py — all
unchanged.

---

## 17. PostgreSQL Verification

Ran `scripts/verify_layer5_step6_postgres.py` against the live
PostgreSQL 15.10 instance.

### Baseline (pre-UI-ops)

```
parcels            = 18
risk_assessments   = 55
alerts             = 25
audit_logs         = 36
document_evidence  = 0
PARC001 risk_score = 15
```

### After POST (one evidence + one audit_log)

```
✓ parcels              delta=+0
✓ risk_assessments     delta=+0
✓ alerts               delta=+0
✓ audit_logs           delta=+1  (expected)
✓ document_evidence    delta=+1  (expected)
```

### After quality UI ops (3 GET quality endpoints)

```
✓ parcels              quality_delta=+0
✓ risk_assessments     quality_delta=+0
✓ alerts               quality_delta=+0
✓ audit_logs           quality_delta=+0
✓ document_evidence    quality_delta=+0
PARC001 risk_score:    15 → 15
PARC001 statutory:     hash unchanged
```

**Quality UI operations cause ZERO database mutations.**

### Privacy scan (live)

```
PASS — no sensitive patterns in any quality snapshot or parcel summary.
```

### Final verdict

```
FINAL: PASS
```

---

## 18. Browser Verification

Ran `scripts/verify_layer5_step6_browser.py` which:
1. Starts a uvicorn backend (if not running).
2. POSTs an evidence row to document 1 (the only write).
3. Hits the 3 quality endpoints via real HTTP.
4. (If frontend on :3000 is up) opens Playwright chromium, navigates
   to `/command-center/parcel/PARC001`, and locates:
   - The "Document evidence" section heading.
   - The "Document evidence quality" summary.
   - (After clicking a document) the "Evidence quality" panel.
   - The "Risk intelligence" section (must remain unchanged).

### Result

```
[1] POST /documents/1/evidence → 201 (evidence_id=32, version=1)
[2] GET /documents/1/evidence/latest/quality → 200 (quality_status=high, confidence=0.95)
[3] GET /parcels/1/evidence/quality → 200 (average_confidence=0.95, quality_status_counts={high:1})

[4] Browser automation:
    FOUND_DOCUMENT_EVIDENCE
    FOUND_PARCEL_QUALITY_SUMMARY
    CLICKED_DOCUMENT
    FOUND_EVIDENCE_QUALITY_PANEL
    FOUND_RISK_INTELLIGENCE
    ✓ Document Evidence section found
    ✓ Parcel quality summary found
    ✓ Evidence Quality panel found
    ✓ Risk Intelligence (unchanged) found

FINAL: API=PASS  Browser=PASS
```

The Playwright browser successfully:
- Loaded the parcel detail page.
- Located the Document Evidence section.
- Located the parcel-level quality summary.
- Clicked a document card to expand it.
- Located the Evidence Quality panel (rendered after expand).
- Confirmed the Risk Intelligence section is still present (unchanged).

---

## 19. Performance

### No N+1 quality requests

The parcel quality summary uses ONE request
(`GET /parcels/{id}/evidence/quality`) which the backend serves with
2 SQL queries (same as Step 5). The frontend does NOT make one
quality request per document.

### No request loops

- `useParcelEvidenceQuality` fires once per `parcelId` change. The
  `refetchToken` counter is the only way to trigger a re-fetch.
- `useLatestEvidenceQuality` fires once per `documentId` change.
- `useEvidenceQuality` fires once per `(documentId, evidenceId)` change.
- All `refetch` callbacks are wrapped in `useCallback([], ...)` so
  their identity is stable.

### No polling

The quality hooks are request/response. No background loops, no
intervals, no SSE/WebSocket.

### No duplicate quality fetches

The `useLatestEvidenceQuality(documentId)` hook is used in TWO places
(`InlineEvidenceDetail` and `DocumentEvidenceDetail`). However, only
ONE of these is mounted at a time — `InlineEvidenceDetail` renders
when the user expands a document card inline; `DocumentEvidenceDetail`
renders as a separate Card below. They are not both mounted for the
same document simultaneously.

### No unnecessary page reload

The `handlePersisted` callback only triggers `refetch()` +
`refetchQuality()` + `qRefetch()` — not a full Next.js page reload.

### No frontend quality recomputation

Verified by 5 dedicated tests in
`TestNoFrontendQualityCalculation`. The frontend source does NOT
define any `derive_quality_status`, `calculate_field_completeness`,
`calculate_provenance_completeness`, or `compute_average_confidence`
function. All quality values come from the backend response object.

---

## 20. Files Created

| Path | Purpose |
|---|---|
| `frontend/src/lib/__tests__/layer5-quality.test.ts` | 74 frontend tests covering all 22 required test groups. |
| `scripts/verify_layer5_step6_postgres.py` | Real PostgreSQL verification — proves quality UI ops cause zero DB mutations. |
| `scripts/verify_layer5_step6_browser.py` | Browser smoke test — uses Playwright to verify the rendered DOM. |
| `docs/LAYER5_STEP6_EVIDENCE_QUALITY_UI_IMPLEMENTATION_REPORT.md` | This report. |

---

## 21. Files Modified

| Path | Change |
|---|---|
| `frontend/src/types/api.ts` | Added `EvidenceQualityDimensions`, `EvidenceQualitySnapshot`, `ParcelEvidenceQualitySummary` interfaces. Added `EVIDENCE_QUALITY_LABELS`, `EVIDENCE_QUALITY_VARIANTS`, `EVIDENCE_QUALITY_EXPLANATION` UI constants. |
| `frontend/src/hooks/useEvidence.ts` | Added `useLatestEvidenceQuality`, `useEvidenceQuality`, `useParcelEvidenceQuality` hooks. Existing 4 hooks unchanged. |
| `frontend/src/components/panels/sections/EvidenceDetail.tsx` | Added optional `quality` / `qualityLoading` / `qualityError` / `onQualityRetry` props. Added `EvidenceQualityPanel` + `QualityDimensionRow` subcomponents. Existing props and rendering unchanged (backward compatible). |
| `frontend/src/components/panels/sections/DocumentEvidenceSection.tsx` | Added `useParcelEvidenceQuality` + `useLatestEvidenceQuality` integration. Added `ParcelQualitySummary` + `InlineEvidenceDetail` subcomponents. `handlePersisted` now refreshes both evidence AND quality. Existing document cards and Extract button unchanged. |

**The RiskEngine, RiskAssessment, Alert, AuditLog, Document,
DocumentEvidence, EvidenceQualityService, and evidence_quality.py
are unchanged. No backend changes. No migrations. No new database
tables. No new columns.**

---

## 22. Known Limitations

1. **The parcel quality summary is only fetched once per parcel
   selection.** It does not auto-refresh when a new evidence is
   persisted on a different document — the `handlePersisted` callback
   explicitly calls `refetchQuality()` to handle this. A future step
   could add WebSocket-based real-time updates if needed.

2. **The quality panel's explanation tooltip uses the native `title`
   attribute.** This is keyboard-accessible but not visually styled.
   A future step could replace it with a Radix Tooltip component for a
   richer UX.

3. **The `useLatestEvidenceQuality` hook is used in two components
   (`InlineEvidenceDetail` and `DocumentEvidenceDetail`).** Only one
   is mounted at a time, so there's no duplicate fetch. A future step
   could lift the hook up to the parent to share state explicitly.

4. **The frontend tests are pure-function tests**, not React rendering
   tests. The project's test runner (`tsx --test`) does not support
   JSX/React rendering out of the box. The browser smoke test
   compensates by verifying the rendered DOM via Playwright.

5. **The quality panel does not show `validation_errors` separately.**
   They are already shown in the parent `EvidenceDetail` summary
   header (from the evidence row). The quality panel's
   `validation_errors` field is the same list — no need to duplicate.

6. **The `assessed_at` timestamp is rendered via
   `toLocaleString()`.** The exact format depends on the browser's
   locale. A future step could use a consistent date library if
   uniformity is required.

7. **The quality status badge variants are mapped to Layer 4's Badge
   variants** (e.g. `high` quality → `low` variant = emerald). This
   reuses the existing Badge component without introducing a new
   design system, but it means the variant names are somewhat
   counter-intuitive (high quality uses the "low" variant). A future
   step could add quality-specific variants if the visual distinction
   needs to be sharper.

8. **No "Extract All" button** for the parcel. The user must click
   each document individually. A future step can add a bulk action.

---

## 23. Final PASS / BLOCKED Status

### PASS criteria — all met:

- ✅ Step 5 quality endpoints are integrated correctly (3 hooks + 3 endpoints)
- ✅ Evidence Quality appears in the existing evidence UI (`EvidenceQualityPanel` in `EvidenceDetail`)
- ✅ `quality_status` is displayed correctly (4-tier labels, distinct from risk)
- ✅ Confidence is displayed (percentage + progress bar)
- ✅ Field completeness is displayed (percentage + progress bar)
- ✅ Provenance completeness is displayed (percentage + progress bar)
- ✅ Validation is displayed (mapped via existing labels)
- ✅ Provider is displayed (mapped via existing labels)
- ✅ Extraction version is displayed (verbatim from backend)
- ✅ `assessed_at` is displayed (distinct from `extracted_at`)
- ✅ Parcel quality summary works (`ParcelQualitySummary` at the top of the section)
- ✅ Frontend does not recalculate quality (5 dedicated tests verify)
- ✅ No sensitive information is exposed (snapshot excludes extracted_text, fields, source_text)
- ✅ No RiskEngine integration occurs (source-level + behavioral + live PG verification)
- ✅ No risk data changes (PARC001 risk_score 15→15, RAs 55→55, alerts 25→25)
- ✅ No unnecessary backend/schema changes (zero backend changes, zero migrations)
- ✅ All tests pass (576 backend + 158 frontend)
- ✅ Backend regression passes (mypy, black, ruff clean)
- ✅ TypeScript passes (tsc --noEmit clean)
- ✅ Lint passes (next lint clean)
- ✅ Build passes (all 4 routes compile)
- ✅ PostgreSQL verification passes (zero DB mutations from quality UI ops)
- ✅ Browser verification passes (Playwright found all 4 required UI elements)

### STATUS: ✅ PASS

---

**STOPPING HERE. DO NOT START LAYER 5 STEP 7.**
