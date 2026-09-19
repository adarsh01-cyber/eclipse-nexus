# Phase 8 — Customer Experience Architecture

**Step 8.0 — Repository & Architecture Audit**
**Date:** 2026-09-19
**Status:** COMPLETE

---

## 1. Executive Summary

Eclipse Nexus is a National Land Acquisition Intelligence & Decision System. Layers 0–7 are implemented and operational. This audit catalogues the existing architecture as the foundation for Phase 8: transforming the system from a single government Command Center into a two-sided platform with both Citizen and Government portals.

---

## 2. Existing Layer Inventory

| Layer | Name | Status | Key Components |
|-------|------|--------|----------------|
| 0 | Foundation | ✅ Locked | FastAPI, PostgreSQL+PostGIS, Docker Compose, Next.js, Redis, MinIO, Qdrant |
| 1 | Domain/Data Model | ✅ Locked | 16 ORM models, Alembic migrations, seed data, full CRUD API |
| 2 | UI Architecture | ✅ Locked | Command Center shell, LeftNav, TopBar, StatusBar, panel system |
| 3 | GIS/PostGIS | ✅ Locked | Mapbox GL, ParcelLayer, viewport-aware loading, spatial queries |
| 4 | Deterministic RiskEngine | ✅ Locked | 9 dimensions, 32+ rules, evidence adapter, risk alerts lifecycle |
| 5 | Document/OCR/Evidence | ✅ Locked | Local OCR (Tesseract+pdfplumber+pymupdf), evidence persistence, quality scoring |
| 6 | Decision Intelligence | ✅ Locked | DecisionEngine — read-only, consumes risk+evidence, blocking conditions |
| 7 | Contextual Intelligence | ✅ Locked | IntelligenceEngine, hazard/environment/infrastructure providers |

---

## 3. Technology Stack

### 3.1 Backend
- **Framework:** FastAPI 0.110+
- **Python:** 3.11+
- **ORM:** SQLAlchemy 2.0 (async, asyncpg)
- **Migrations:** Alembic (3 migration files)
- **Package Manager:** Poetry
- **OCR:** Tesseract, pdfplumber, pymupdf, Pillow, pytesseract
- **HTTP Client:** httpx (with HTTP/2)
- **Validation:** Pydantic v2

### 3.2 Frontend
- **Framework:** Next.js 14.2.3 (App Router)
- **React:** 18.3.0
- **Styling:** Tailwind CSS 3.4
- **Map:** Mapbox GL 3.4
- **UI Primitives:** Radix UI (react-slot), class-variance-authority, Lucide icons
- **TypeScript:** 5.4.3
- **Dev tooling:** ESLint, tsx (test runner)

### 3.3 Infrastructure (Docker Compose)
| Service | Image | Port | Purpose |
|---------|-------|------|---------|
| postgres | postgis/postgis:15-3.3 | 5432 | Primary DB with PostGIS |
| redis | redis:7-alpine | 6379 | Caching (future) |
| minio | quay.io/minio/minio:latest | 9000/9001 | Object storage (documents) |
| qdrant | qdrant/qdrant:latest | 6333 | Vector DB (future semantic search) |
| backend | Custom (Python 3.11-slim) | 8000 | FastAPI API |
| frontend | Custom (Node 20-alpine) | 3000 | Next.js UI |

### 3.4 Environment Variables
```
POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, POSTGRES_SERVER, POSTGRES_PORT
REDIS_HOST, REDIS_PORT, REDIS_PASSWORD
MAPBOX_TOKEN
```

---

## 4. Database Schema

### 4.1 Current Tables (16 tables across 3 migrations)

| Table | Layer | FK Parent | Purpose |
|-------|-------|-----------|---------|
| `projects` | L1 | — | Acquisition initiative groups |
| `parcels` | L0/L1 | `projects` | Central land unit |
| `owners` | L1 | — | Legal persons |
| `parcel_owners` | L1 | `parcels`, `owners` | Junction (share %, role) |
| `mutations` | L1 | `parcels` | Title/ownership change records |
| `encumbrances` | L1 | `parcels` | Mortgages, liens, easements |
| `litigation_cases` | L1 | `parcels` | Court cases |
| `awards` | L1 | `parcels` | Formal acquisition awards |
| `payments` | L1 | `awards` | Disbursements |
| `risk_assessments` | L1 | `parcels` | Point-in-time risk snapshots |
| `alerts` | L1 | `parcels` | Automated signals (satellite, dispute, etc.) |
| `documents` | L1 | `parcels` | Uploaded file metadata |
| `officer_actions` | L1 | `parcels` | Officer inspections/notices/decisions |
| `audit_logs` | L1 | — | Append-only audit trail |
| `document_evidence` | L5 | `documents`, `parcels` | Persisted OCR extraction results |
| *(PostGIS spatial_ref_sys)* | L3 | — | Coordinate reference systems |

### 4.2 Alembic Migrations

| File | Description |
|------|-------------|
| `0001_init_schema.py` | Initial parcels table |
| `0002_layer1_domain.py` | All Layer 1 tables, timestamps upgrade |
| `0003_layer5_document_evidence.py` | document_evidence table + JSONB columns |
| `001_init_schema.sql` | Legacy raw SQL (superseded) |

### 4.3 Notable Schema Observations

- **No User/Auth tables exist** — the system currently has zero authentication
- **No grievance/complaint tables exist**
- **No notification tables exist**
- **Owner model** has Aadhaar + PAN fields — suitable for citizen identity
- **ParcelOwner junction** already tracks share % and role — can link citizens to their parcels
- All child tables use `ON DELETE CASCADE` from parcels
- `TimestampMixin` provides `created_at`/`updated_at` on all tables
- `risk_score` is also denormalized onto the `parcels` table for quick access

---

## 5. API Architecture

### 5.1 Router Structure

All routes under `/api/v1/`:

| Router | Prefix | Tag | Layer |
|--------|--------|-----|-------|
| `projects` | `/projects` | projects | L1 |
| `gis` | `/parcels` (registered before parcels) | gis | L3 |
| `risk` | `/parcels` (registered before parcels) | risk | L4 |
| `risk.summary_router` | (root) | risk | L4 |
| `parcels` | `/parcels` | parcels | L1 |
| `owners` | `/owners` | owners | L1 |
| `awards` | `/awards` | awards | L1 |
| `alerts` | `/alerts` | alerts | L4 |
| `intelligence` | (root, parcel-scoped) | intelligence | L5 |
| `evidence` | (root, parcel-scoped) | evidence | L5 |
| `evidence_quality` | (root, parcel-scoped) | evidence-quality | L5 |
| `decision` | (root, parcel-scoped) | decision | L6 |
| `intelligence_layer` | (root, parcel-scoped) | intelligence | L7 |

### 5.2 Critical API Observations

- **No authentication middleware** — all endpoints are public
- **No authorization checks** — any client can access any data
- **CORS** restricted to `http://localhost:3000` (dev only)
- API routing order matters — GIS and risk routers registered before parcels to prevent path collision with `{parcel_id}` capture
- Frontend proxies all `/api/v1/*` requests to `http://backend:8000` via Next.js rewrites

### 5.3 Health Endpoint
- `GET /health` → `{"status": "ok"}`

---

## 6. Frontend Architecture

### 6.1 Routing

| Route | Purpose |
|-------|---------|
| `/` | Redirects to `/command-center` |
| `/command-center` | Main Command Center (government view) |
| `/command-center/alerts` | Alert management page |
| `/command-center/parcel/[id]` | Parcel detail route |

### 6.2 Component Architecture

```
src/
├── app/                          # Next.js App Router pages
│   ├── layout.tsx                # Root layout (html/body)
│   ├── page.tsx                  # Redirect → /command-center
│   ├── globals.css               # Global styles
│   └── command-center/
│       ├── page.tsx              # Command Center orchestrator
│       ├── alerts/               # Alert management
│       └── parcel/               # Parcel detail
├── components/
│   ├── shell/                    # App shell (CommandCenterShell, TopBar, LeftNav, StatusBar, MapCanvas)
│   ├── panels/                   # Content panels (Overview, ParcelList, Risk, Alert, ParcelDetail)
│   │   └── sections/             # 15 section components (Risk, Documents, Evidence, Intelligence, etc.)
│   ├── map/                      # Map components (ParcelLayer, MapViewport, MapLegend, etc.)
│   ├── ui/                       # Shared primitives (Badge, Button, Card, Skeleton, Stat, etc.)
│   ├── data/                     # Data display (ApiStatus, RiskBadge)
│   └── store/                    # UI state (UIContext)
├── hooks/                        # 9 data-fetching hooks
├── lib/                          # API client + privacy utils
└── types/
    └── api.ts                    # 826-line TypeScript type definitions
```

### 6.3 State Management
- **UIContext** — React Context for UI state (selected parcel, active view, viewport bbox, drawer state)
- No global auth state, no user context, no role-based rendering

### 6.4 API Client
- Custom `apiGet`/`apiPost`/`apiPatch`/`apiPut`/`apiDelete` wrappers in `lib/api.ts`
- Typed responses, 404-safe GET, AbortController support
- No auth token injection — requests are unauthenticated

---

## 7. Protected Systems — Integrity Assessment

| System | Files | Size | Status |
|--------|-------|------|--------|
| **RiskEngine** | `risk/engine.py`, `risk/rules.py`, `risk/config.py`, `risk/models.py`, `risk/alerts.py`, `risk/evidence_adapter.py` | ~83 KB | ✅ INTACT |
| **DecisionEngine** | `decision/engine.py`, `decision/config.py`, `decision/models.py` | ~42 KB | ✅ INTACT |
| **IntelligenceEngine** | `intelligence_layer/engine.py`, `intelligence_layer/models.py`, `intelligence_layer/config.py`, `intelligence_layer/providers/*` | ~14 KB | ✅ INTACT |
| **Document/OCR Pipeline** | `intelligence/ocr.py`, `intelligence/extractor.py`, `intelligence/service.py`, `intelligence/evidence_service.py`, `intelligence/evidence_quality.py`, `intelligence/evidence_quality_service.py`, `intelligence/validator.py`, `intelligence/file_resolver.py`, `intelligence/config.py`, `intelligence/models.py` | ~83 KB | ✅ INTACT |
| **GIS/PostGIS** | `api/v1/endpoints/gis.py` + frontend map components | ~30 KB | ✅ INTACT |
| **Database Schema** | 16 models, 3 migrations | — | ✅ INTACT |
| **Docker Environment** | `docker-compose.yml`, 2 Dockerfiles | — | ✅ INTACT |

---

## 8. Test Suite Inventory

### 8.1 Unit/Integration Tests (backend/tests/)

| Test File | Layer | Size |
|-----------|-------|------|
| `test_layer1_domain.py` | L1 | 15.8 KB |
| `test_layer1_api.py` | L1 | 11.6 KB |
| `test_layer3_gis.py` | L3 | 20.8 KB |
| `test_layer3_gis_integration.py` | L3 | 11.8 KB |
| `test_layer4_risk.py` | L4 | 26.7 KB |
| `test_layer4_risk_alerts.py` | L4 | 15.0 KB |
| `test_layer4_risk_alert_lifecycle.py` | L4 | 19.1 KB |
| `test_layer4_risk_api.py` | L4 | 16.4 KB |
| `test_layer4_risk_dashboard.py` | L4 | 16.2 KB |
| `test_layer4_risk_sync.py` | L4 | 5.9 KB |
| `test_layer5_intelligence.py` | L5 | 12.1 KB |
| `test_layer5_step2_real_ocr.py` | L5 | 48.3 KB |
| `test_layer5_step3_evidence.py` | L5 | 53.5 KB |
| `test_layer5_step5_evidence_quality.py` | L5 | 40.4 KB |
| `test_layer5_step7_evidence_integration.py` | L5 | 37.2 KB |
| `test_layer6_step2_decision.py` | L6 | 19.6 KB |
| `test_layer7_step2_intelligence.py` | L7 | 18.6 KB |
| `test_seed_insert_sqlite.py` | L1 | 11.3 KB |
| `test_seed_layer1.py` | L1 | 8.5 KB |
| `conftest.py` | — | 8.4 KB |

### 8.2 Verification Scripts (scripts/)
13 scripts for end-to-end verification of Layers 5–7 (Postgres + browser).

---

## 9. Gaps Identified for Phase 8

### 9.1 Authentication & Authorization (CRITICAL — Step 8.1)
- **No User model** — no concept of user accounts
- **No authentication middleware** — all endpoints are public
- **No RBAC** — no roles (citizen, officer, admin)
- **No JWT/session infrastructure** — no token generation or validation
- **No password hashing** — no auth utility
- **No `Depends()` auth guards** on any endpoint

### 9.2 Citizen Portal (Steps 8.2–8.8)
- **No citizen-facing UI** — only the government Command Center exists
- **No citizen route structure** — `/citizen/*` routes do not exist
- **No citizen data isolation** — ParcelOwner junction exists but no user-to-owner mapping
- **No complaint/grievance model or table** — must be created
- **No complaint tracking tokens** — must be created
- **No citizen notification system** — must be created

### 9.3 Government Portal Enhancements (Steps 8.9–8.15)
- **No government user management** — must be created
- **No task/workflow assignment** — OfficerAction model exists but has no user linkage
- **No field verification workflow** — must be created
- **No due diligence workflow** — must be created
- **No report generation** — must be created
- **No search infrastructure** — Qdrant is deployed but not integrated

### 9.4 Platform Services (Steps 8.13–8.18)
- **No notification system** (email, SMS, in-app)
- **No security audit hardening** — no rate limiting, no input sanitization beyond Pydantic
- **No end-to-end tests** for multi-user scenarios

---

## 10. Phase 8 Architecture Blueprint

### 10.1 Dual-Portal Architecture

```
                    ECLIPSE NEXUS
                         │
           ┌─────────────┴─────────────┐
           │                           │
    CITIZEN PORTAL              GOVERNMENT PORTAL
    /citizen/*                  /command-center/* (existing)
           │                           │
     My Land                    Command Center (existing)
     Payments                   GIS (existing)
     Documents                  Risk Intelligence (existing)
     Complaints                 Evidence (existing)
     Status                     Decision Intelligence (existing)
     Notifications              Tasks (new)
     Help                       Field Verification (new)
                                Reports (new)
                                Audit (new)
                                Grievance Mgmt (new)
           │                           │
           └─────────────┬─────────────┘
                         │
                  SHARED PLATFORM
                         │
           PostgreSQL + PostGIS (existing)
           Documents / Evidence (existing)
           Risk (existing)
           Intelligence (existing)
           Decision (existing)
           Auth / RBAC (new — Step 8.1)
           Notifications (new — Step 8.13)
           Search (new — Step 8.14)
```

### 10.2 Proposed New Database Tables (Phase 8)

| Table | Step | Purpose |
|-------|------|---------|
| `users` | 8.1 | User accounts (citizen + government) |
| `roles` | 8.1 | Role definitions (citizen, officer, admin, etc.) |
| `user_roles` | 8.1 | Junction: user ↔ role |
| `user_owners` | 8.4 | Links a user account to an Owner record |
| `complaints` | 8.6 | Grievance/complaint records |
| `complaint_tokens` | 8.8 | Public tracking tokens for complaints |
| `notifications` | 8.13 | In-app notification queue |
| `field_verifications` | 8.10 | Field verification tasks + results |
| `due_diligences` | 8.11 | Due diligence checklist + results |

### 10.3 New Backend Modules (Phase 8)

| Module | Step | Purpose |
|--------|------|---------|
| `app/auth/` | 8.1 | JWT generation, password hashing, auth deps |
| `app/api/v1/endpoints/auth.py` | 8.1 | Login, register, token refresh |
| `app/models/user.py` | 8.1 | User + Role ORM models |
| `app/api/v1/endpoints/citizen.py` | 8.4 | Citizen-facing parcel/payment/document APIs |
| `app/api/v1/endpoints/complaints.py` | 8.6 | Complaint CRUD |
| `app/api/v1/endpoints/notifications.py` | 8.13 | Notification delivery |
| `app/api/v1/endpoints/search.py` | 8.14 | Qdrant-powered search |
| `app/api/v1/endpoints/reports.py` | 8.15 | Report generation |

### 10.4 New Frontend Routes (Phase 8)

| Route | Step | Purpose |
|-------|------|---------|
| `/login` | 8.1 | Shared login page |
| `/register` | 8.1 | Citizen registration |
| `/citizen` | 8.2 | Citizen portal shell + dashboard |
| `/citizen/land` | 8.4 | My Land (citizen's parcels) |
| `/citizen/payments` | 8.5 | Compensation tracking |
| `/citizen/documents` | 8.5 | Document viewer |
| `/citizen/complaints` | 8.6 | File/track complaints |
| `/citizen/notifications` | 8.13 | Notification inbox |
| `/command-center/grievances` | 8.9 | Government grievance management |
| `/command-center/field-verification` | 8.10 | Field verification workflow |
| `/command-center/reports` | 8.15 | Report dashboard |

### 10.5 Security Model

```
Citizen Isolation:
  User → user_owners → Owner → parcel_owners → Parcel
  Every citizen API query MUST be scoped to the authenticated user's linked parcels.
  URL manipulation must NOT expose other citizens' data.

Government RBAC:
  User → user_roles → Role → permissions
  Roles: admin, collector, tehsildar, surveyor, patwari, officer
  Each role gets access to specific endpoints + data scopes.

Backend enforcement:
  All citizen APIs: Depends(get_current_citizen) → filters by user's owner_ids
  All government APIs: Depends(get_current_officer) → checks role permission
  Frontend hiding is SUPPLEMENTARY, never the sole gate.

Grievance status distinction:
  CITIZEN STATUS: reported / alleged / claimed
  GOVERNMENT STATUS: under_review / verified / confirmed / rejected
  A citizen allegation must NEVER automatically become an official finding.
```

---

## 11. Compatibility Analysis

### 11.1 What MUST NOT Change
- RiskEngine computation logic (risk/engine.py, risk/rules.py)
- DecisionEngine computation logic (decision/engine.py)
- IntelligenceEngine computation logic (intelligence_layer/engine.py)
- Document/OCR pipeline (intelligence/*.py)
- GIS spatial queries (api/v1/endpoints/gis.py)
- Existing database tables/columns (additive-only changes allowed)
- Docker Compose service topology
- Existing API response shapes (additive fields only)
- Seed data integrity

### 11.2 What CAN Be Extended (Additive)
- New database tables via new Alembic migrations
- New API endpoints on new routers
- New frontend routes under `/citizen/*` and `/login`
- New auth middleware wrapping existing endpoints (non-breaking in dev)
- New fields on existing Pydantic schemas (backward-compatible)
- New UI components in `components/`
- New hooks in `hooks/`
- New types in `types/api.ts`

### 11.3 What Requires Careful Change
- `main.py` — CORS origins may need expansion for citizen portal
- `api.py` — new router registrations (additive, order-sensitive)
- `next.config.js` — may need additional rewrites
- `layout.tsx` — may need to support portal-specific layouts
- `docker-compose.yml` — env var additions only

---

## 12. Dependencies for Step 8.1

Step 8.1 (Authentication + RBAC) requires:

**Backend:**
- New dependency: `python-jose[cryptography]` (JWT) or `PyJWT`
- New dependency: `passlib[bcrypt]` (password hashing)
- New module: `app/auth/` (JWT utils, password utils, auth dependencies)
- New models: `User`, `Role`, `UserRole`
- New migration: `0004_auth_users_roles`
- New endpoint router: `app/api/v1/endpoints/auth.py`
- Registration in `api.py`

**Frontend:**
- Auth context provider
- Login page component
- Token storage (httpOnly cookie preferred)
- Auth-aware API client (token injection)
- Protected route wrapper

**Infrastructure:**
- No new Docker services required
- JWT secret key in `.env`

---

## 13. Risk Assessment for Phase 8

| Risk | Severity | Mitigation |
|------|----------|------------|
| Auth middleware breaks existing dev workflow | Medium | Make auth optional in dev mode initially; enforce in Step 8.17 |
| Citizen data isolation failure | **Critical** | Server-side enforcement + comprehensive test suite |
| Database migration breaks existing data | High | Additive-only migrations; reversible where possible |
| Frontend routing conflicts | Low | Separate route trees (/citizen, /command-center, /login) |
| Performance degradation from auth checks | Low | JWT validation is stateless and fast |
| CORS misconfiguration | Medium | Explicit origin list; never wildcard with credentials |

---

## 14. Conclusion

The Eclipse Nexus repository is well-structured with clearly separated layers. The existing architecture supports Phase 8 extension through:

1. **Additive database migrations** (no destructive changes)
2. **New API routers** (registered alongside existing ones)
3. **New frontend route trees** (parallel to existing Command Center)
4. **New auth middleware** (wrapping existing endpoints non-destructively)

All 7 existing layers are intact and operational. No modifications to protected systems are required for the Phase 8 audit step.

**Next Step:** 8.1 — Authentication + RBAC

---

*Document generated during Step 8.0 audit. No code changes were made.*
