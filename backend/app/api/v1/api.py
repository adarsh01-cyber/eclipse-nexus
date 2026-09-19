"""Aggregates all v1 API routers under the ``/api/v1`` prefix.

Route registration order matters for FastAPI path matching. The GIS
router is registered BEFORE the parcels router so that
``GET /api/v1/parcels/stats`` is matched as a literal path rather
than being intercepted by ``GET /api/v1/parcels/{parcel_id}`` (which
would otherwise treat ``"stats"`` as a parcel_id).

The Layer 4 risk router is also registered before the parcels router
so ``GET /api/v1/risk/summary`` is matched as a literal path. The
parcel-nested risk routes
(``/parcels/{parcel_id}/risk/assess``, ``/parcels/{parcel_id}/risk/latest``)
are more specific than ``/parcels/{parcel_id}`` and match regardless
of order.
"""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    alerts,
    awards,
    decision,
    evidence,
    evidence_quality,
    gis,
    intelligence,
    intelligence_layer,
    owners,
    parcels,
    projects,
    risk,
)

api_router = APIRouter()
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
# Register GIS + risk routers BEFORE the parcels router so literal paths
# (``/parcels/stats``, ``/parcels/risk/summary``) win over ``/parcels/{parcel_id}``.
api_router.include_router(gis.router, prefix="/parcels", tags=["gis"])
api_router.include_router(risk.router, prefix="/parcels", tags=["risk"])
api_router.include_router(risk.summary_router, tags=["risk"])
api_router.include_router(parcels.router, prefix="/parcels", tags=["parcels"])
api_router.include_router(owners.router, prefix="/owners", tags=["owners"])
api_router.include_router(awards.router, prefix="/awards", tags=["awards"])
api_router.include_router(alerts.router, prefix="/alerts", tags=["alerts"])
# Layer 5 — Document Intelligence (Step 1/2 — on-demand extraction)
api_router.include_router(intelligence.router, tags=["intelligence"])
# Layer 5 / Step 3 — Document Evidence persistence
api_router.include_router(evidence.router, tags=["evidence"])
# Layer 5 / Step 5 — Evidence Quality (read-only)
api_router.include_router(evidence_quality.router, tags=["evidence-quality"])
# Layer 6 / Step 2 — Decision Intelligence (read-only)
api_router.include_router(decision.router, tags=["decision"])
# Layer 7 / Step 2 — Contextual Intelligence (read-only)
api_router.include_router(intelligence_layer.router, tags=["intelligence"])
