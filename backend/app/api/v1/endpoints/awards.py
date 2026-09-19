"""Award API endpoints.

    GET    /api/v1/awards/{id}/payments  list payments against an award
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.models.award import Award as AwardModel
from app.models.payment import Payment as PaymentModel
from app.schemas.award import Payment

router = APIRouter()


@router.get("/{award_id}/payments", response_model=list[Payment])
async def list_award_payments(
    award_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    # Verify the award exists so we return 404 instead of an empty list.
    award_result = await db.execute(select(AwardModel).where(AwardModel.id == award_id))
    if award_result.scalar_one_or_none() is None:
        raise not_found("Award", award_id)

    result = await db.execute(
        select(PaymentModel)
        .where(PaymentModel.award_id == award_id)
        .offset(skip)
        .limit(limit)
        .order_by(PaymentModel.payment_date.desc())
    )
    return result.scalars().all()
