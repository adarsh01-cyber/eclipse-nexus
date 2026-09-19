"""Alert API endpoints.

    GET    /api/v1/alerts/                list alerts (paginated, filterable)
    POST   /api/v1/alerts/                 create an alert
    PATCH  /api/v1/alerts/{id}             acknowledge an alert
    GET    /api/v1/alerts/{id}            get an alert by id

Layer 4 Step 6: The PATCH endpoint now creates an AuditLog entry when
acknowledgement state changes, following the existing audit pattern
(action="update", actor="system"). No schema changes required.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.db.session import get_db
from app.models.alert import Alert as AlertModel
from app.models.audit_log import AuditLog as AuditLogModel
from app.schemas.alert import Alert, AlertCreate, AlertUpdate

router = APIRouter()


@router.get("/", response_model=list[Alert])
async def list_alerts(
    parcel_id: int | None = Query(None, description="Filter by parcel id"),
    severity: str | None = Query(None, description="Filter by severity"),
    acknowledged: bool | None = Query(None, description="Filter by ack state"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    stmt = select(AlertModel)
    if parcel_id is not None:
        stmt = stmt.where(AlertModel.parcel_id == parcel_id)
    if severity is not None:
        stmt = stmt.where(AlertModel.severity == severity)
    if acknowledged is not None:
        stmt = stmt.where(AlertModel.acknowledged == acknowledged)
    stmt = stmt.order_by(AlertModel.triggered_at.desc()).offset(skip).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("/", response_model=Alert, status_code=201)
async def create_alert(
    alert_in: AlertCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    alert = AlertModel(**alert_in.model_dump())
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert


@router.get("/{alert_id}", response_model=Alert)
async def get_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(AlertModel).where(AlertModel.id == alert_id))
    alert = result.scalar_one_or_none()
    if alert is None:
        raise not_found("Alert", alert_id)
    return alert


@router.patch("/{alert_id}", response_model=Alert)
async def update_alert(
    alert_id: int,
    alert_in: AlertUpdate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(AlertModel).where(AlertModel.id == alert_id))
    alert = result.scalar_one_or_none()
    if alert is None:
        raise not_found("Alert", alert_id)

    # Track what changed for AuditLog
    old_acknowledged = alert.acknowledged
    updates = alert_in.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(alert, field, value)

    # Create AuditLog if the acknowledged state actually changed
    if "acknowledged" in updates and old_acknowledged != updates["acknowledged"]:
        audit = AuditLogModel(
            entity_type="alert",
            entity_id=alert.id,
            action="update",
            changes=json.dumps(
                {
                    "alert_id": alert.id,
                    "parcel_id": int(alert.parcel_id),  # type: ignore[arg-type]
                    "alert_type": str(alert.alert_type),
                    "acknowledged_from": bool(old_acknowledged),
                    "acknowledged_to": bool(updates["acknowledged"]),
                }
            ),
            actor="system",
        )
        db.add(audit)

    await db.commit()
    await db.refresh(alert)
    return alert
