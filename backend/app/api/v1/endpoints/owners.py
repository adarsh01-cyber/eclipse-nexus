"""Owner API endpoints.

    GET    /api/v1/owners/               list owners (paginated)
    GET    /api/v1/owners/{id}           get an owner by id
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.models.owner import Owner as OwnerModel
from app.schemas.owner import Owner

router = APIRouter()


@router.get("/", response_model=list[Owner])
async def list_owners(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(OwnerModel).offset(skip).limit(limit))
    return result.scalars().all()


@router.get("/{owner_id}", response_model=Owner)
async def get_owner(
    owner_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(OwnerModel).where(OwnerModel.id == owner_id))
    owner = result.scalar_one_or_none()
    if owner is None:
        raise not_found("Owner", owner_id)
    return owner
