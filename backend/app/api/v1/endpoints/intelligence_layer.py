"""Layer 7 / Step 2 — Intelligence API endpoint.

    GET /api/v1/parcels/{parcel_id}/intelligence

Read-only endpoint that returns an IntelligenceSnapshot.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.intelligence_layer.engine import IntelligenceEngine
from app.intelligence_layer.models import IntelligenceSnapshot
from app.models.parcel import Parcel as ParcelModel

router = APIRouter()


@router.get(
    "/parcels/{parcel_id}/intelligence",
    response_model=IntelligenceSnapshot,
)
async def get_parcel_intelligence(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return an IntelligenceSnapshot for a parcel.

    Computed on-demand from fixture-based providers. Read-only — no
    database mutations. Returns 404 if parcel not found. Returns 200
    with empty signals if no intelligence matches.
    """
    result = await db.execute(
        select(ParcelModel.id).where(ParcelModel.parcel_id == parcel_id)
    )
    if result.scalar_one_or_none() is None:
        raise not_found("Parcel", parcel_id)

    engine = IntelligenceEngine(db)
    snapshot = await engine.assess(parcel_id)
    if snapshot is None:
        raise not_found("Parcel", parcel_id)

    return snapshot
