"""Layer 6 / Step 2 — Decision Intelligence API endpoint.

    GET /api/v1/parcels/{parcel_id}/decision

Read-only endpoint that returns a DecisionIntelligenceSnapshot.

The snapshot is computed on-demand from:
  - Latest RiskAssessment (persisted)
  - Active (unacknowledged) alerts
  - Latest DocumentEvidence + EvidenceQuality
  - Parcel procedural status

NO database writes. NO risk recalculation. NO alerts created.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.decision.engine import DecisionEngine
from app.decision.models import DecisionIntelligenceSnapshot
from app.models.parcel import Parcel as ParcelModel

router = APIRouter()


@router.get(
    "/parcels/{parcel_id}/decision",
    response_model=DecisionIntelligenceSnapshot,
)
async def get_parcel_decision(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return a DecisionIntelligenceSnapshot for a parcel.

    The snapshot is computed on-demand from authoritative upstream
    data. It does NOT recalculate risk scores, create alerts, or
    write to the database.

    Returns 404 if the parcel does not exist.
    Returns 200 with decision_state=INSUFFICIENT_INFORMATION if no
    RiskAssessment or evidence exists.
    """
    # Validate parcel exists
    result = await db.execute(
        select(ParcelModel.id).where(ParcelModel.parcel_id == parcel_id)
    )
    if result.scalar_one_or_none() is None:
        raise not_found("Parcel", parcel_id)

    engine = DecisionEngine(db)
    snapshot = await engine.assess(parcel_id)
    if snapshot is None:
        raise not_found("Parcel", parcel_id)

    return snapshot
