"""Parcel API endpoints.

Top-level parcel CRUD (unchanged from Layer 0) plus nested read-only
endpoints that expose the per-parcel children required by Layer 1:

    GET    /api/v1/parcels/                          list parcels
    POST   /api/v1/parcels/                          create parcel
    GET    /api/v1/parcels/{parcel_id}              get parcel by business id
    GET    /api/v1/parcels/{parcel_id}/litigation   list litigation cases
    GET    /api/v1/parcels/{parcel_id}/encumbrances list encumbrances
    GET    /api/v1/parcels/{parcel_id}/awards       list awards
    GET    /api/v1/parcels/{parcel_id}/risk         list risk assessments
    GET    /api/v1/parcels/{parcel_id}/documents     list documents
    GET    /api/v1/parcels/{parcel_id}/actions       list officer actions

The nested endpoints all use the string business identifier
``parcel_id`` (e.g. ``"PARC001"``) to stay consistent with the existing
``GET /api/v1/parcels/{parcel_id}`` route — they share the parent
``/parcels`` router prefix.

Layer 3 (additive, backward-compatible) extends the top-level
``GET /api/v1/parcels/`` endpoint with two optional filter groups:

* **Bounding-box viewport filter** — ``west``, ``south``, ``east``,
  ``north``. All four must be supplied together; partial supply returns
  HTTP 422. Uses ``ST_Intersects(geometry, ST_MakeEnvelope(...))`` so
  the existing GiST spatial index is used.
* **Project filter** — ``project_id``. Uses the existing
  ``ix_parcels_project_id`` index.

When no Layer 3 params are supplied the response is identical to Layer 1
(plain pagination).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from geoalchemy2 import functions as gfunc
from sqlalchemy import select
from sqlalchemy.exc import ArgumentError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import bad_request, not_found
from app.db.session import get_db
from app.models.award import Award as AwardModel
from app.models.document import Document as DocumentModel
from app.models.encumbrance import Encumbrance as EncumbranceModel
from app.models.litigation import LitigationCase as LitigationCaseModel
from app.models.officer_action import OfficerAction as OfficerActionModel
from app.models.parcel import Parcel as ParcelModel
from app.models.risk_assessment import RiskAssessment as RiskAssessmentModel
from app.schemas.award import Award
from app.schemas.document import Document
from app.schemas.encumbrance import Encumbrance
from app.schemas.litigation import LitigationCase
from app.schemas.officer_action import OfficerAction
from app.schemas.parcel import Parcel, ParcelCreate
from app.schemas.risk_assessment import RiskAssessment

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _apply_bbox_filter(
    stmt,
    west: float | None,
    south: float | None,
    east: float | None,
    north: float | None,
):
    """Apply a bounding-box viewport filter to a Parcel select statement.

    Bbox params are all-or-nothing: if any of the four is ``None`` we
    require all four to be ``None`` (no filter); otherwise we raise
    ``HTTPException(422)`` so the caller surfaces a clean validation
    error instead of silently returning every parcel.

    Uses ``ST_Intersects(geometry, ST_MakeEnvelope(w, s, e, n, 4326))``
    which the existing GiST index ``idx_parcels_geometry`` accelerates.
    """
    supplied = [v for v in (west, south, east, north) if v is not None]
    if len(supplied) == 0:
        return stmt  # no filter
    if len(supplied) != 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "bbox parameters are all-or-nothing: supply all of "
                "west, south, east, north, or none of them."
            ),
        )
    try:
        envelope = gfunc.ST_MakeEnvelope(west, south, east, north, 4326)
    except ArgumentError as exc:  # defensive — ST_MakeEnvelope validates ranges
        raise bad_request(f"Invalid bbox: {exc}") from exc
    return stmt.where(gfunc.ST_Intersects(ParcelModel.geometry, envelope))


async def _get_parcel_or_404(
    db: AsyncSession,
    parcel_id: str,
) -> ParcelModel:
    """Resolve a Parcel by its string business id, or raise 404."""
    result = await db.execute(
        select(ParcelModel).where(ParcelModel.parcel_id == parcel_id)
    )
    parcel = result.scalar_one_or_none()
    if parcel is None:
        raise not_found("Parcel", parcel_id)
    return parcel


async def _list_children(
    db: AsyncSession,
    parcel_id: str,
    model,
    order_by_col=None,
    skip: int = 0,
    limit: int = 100,
):
    """Resolve the parcel, then list its child rows ordered newest-first."""
    parcel = await _get_parcel_or_404(db, parcel_id)
    stmt = select(model).where(model.parcel_id == parcel.id)
    if order_by_col is not None:
        stmt = stmt.order_by(order_by_col.desc())
    stmt = stmt.offset(skip).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


# ---------------------------------------------------------------------------
# Top-level CRUD (extended in Layer 3 with bbox + project_id filters)
# ---------------------------------------------------------------------------


@router.get("", response_model=list[Parcel])
async def read_parcels(
    skip: int = 0,
    limit: int = 100,
    west: float | None = Query(None, description="Viewport west longitude"),
    south: float | None = Query(None, description="Viewport south latitude"),
    east: float | None = Query(None, description="Viewport east longitude"),
    north: float | None = Query(None, description="Viewport north latitude"),
    project_id: int | None = Query(None, description="Filter by project id"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """List parcels, optionally filtered by viewport bbox and/or project.

    Backward-compatible: when called with no Layer 3 params, returns
    exactly the same response as Layer 1 (plain pagination).
    """
    stmt = select(ParcelModel)
    stmt = _apply_bbox_filter(stmt, west, south, east, north)
    if project_id is not None:
        stmt = stmt.where(ParcelModel.project_id == project_id)
    stmt = stmt.offset(skip).limit(limit)
    result = await db.execute(stmt)
    parcels = result.scalars().all()
    return parcels


@router.get("/{parcel_id}", response_model=Parcel)
async def read_parcel(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _get_parcel_or_404(db, parcel_id)


@router.post("/", response_model=Parcel, status_code=status.HTTP_201_CREATED)
async def create_parcel(
    parcel_in: ParcelCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    parcel = ParcelModel(**parcel_in.model_dump())
    db.add(parcel)
    await db.commit()
    await db.refresh(parcel)
    return parcel


# ---------------------------------------------------------------------------
# Nested per-parcel read endpoints (Layer 1)
# ---------------------------------------------------------------------------


@router.get("/{parcel_id}/litigation", response_model=list[LitigationCase])
async def list_parcel_litigation(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        LitigationCaseModel,
        order_by_col=LitigationCaseModel.filed_date,
        skip=skip,
        limit=limit,
    )


@router.get("/{parcel_id}/encumbrances", response_model=list[Encumbrance])
async def list_parcel_encumbrances(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        EncumbranceModel,
        order_by_col=EncumbranceModel.id,
        skip=skip,
        limit=limit,
    )


@router.get("/{parcel_id}/awards", response_model=list[Award])
async def list_parcel_awards(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        AwardModel,
        order_by_col=AwardModel.award_date,
        skip=skip,
        limit=limit,
    )


@router.get("/{parcel_id}/risk", response_model=list[RiskAssessment])
async def list_parcel_risk(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        RiskAssessmentModel,
        order_by_col=RiskAssessmentModel.assessed_at,
        skip=skip,
        limit=limit,
    )


@router.get("/{parcel_id}/documents", response_model=list[Document])
async def list_parcel_documents(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        DocumentModel,
        order_by_col=DocumentModel.uploaded_at,
        skip=skip,
        limit=limit,
    )


@router.get("/{parcel_id}/actions", response_model=list[OfficerAction])
async def list_parcel_actions(
    parcel_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    return await _list_children(
        db,
        parcel_id,
        OfficerActionModel,
        order_by_col=OfficerActionModel.action_date,
        skip=skip,
        limit=limit,
    )
