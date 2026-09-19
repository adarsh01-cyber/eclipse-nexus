"""Layer 4 Risk API endpoints.

    POST   /api/v1/parcels/{parcel_id}/risk/assess   — trigger assessment
    GET    /api/v1/parcels/{parcel_id}/risk/latest     — latest assessment
    GET    /api/v1/risk/summary                        — aggregated summary

The risk router is registered under ``/parcels`` so the parcel-nested
routes share the same prefix as the existing ``GET /parcels/{id}/risk``
endpoint (which is preserved unchanged in ``endpoints/parcels.py``).

Persistence:
    - ``POST /risk/assess`` creates a ``RiskAssessment`` row + an
      ``AuditLog`` row atomically.
    - The structured explanation is serialized to JSON and stored in
      the existing ``risk_assessments.explanation`` Text column.
    - No migrations, no new columns.

Security:
    - Aadhaar/PAN values are NEVER included in ``explanation`` or
      ``AuditLog.changes``. The engine uses boolean flags
      (``aadhaar_present``, ``pan_present``) instead.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import not_found
from app.api.v1.endpoints.parcels import _apply_bbox_filter, _get_parcel_or_404
from app.db.session import get_db
from app.models.audit_log import AuditLog as AuditLogModel
from app.models.parcel import Parcel as ParcelModel
from app.models.risk_assessment import RiskAssessment as RiskAssessmentModel
from app.risk.alerts import generate_risk_alerts
from app.risk.engine import RiskEngine
from app.risk.models import RiskAssessmentSnapshot
from app.schemas.risk_assessment import RiskAssessmentSnapshotResponse

router = APIRouter()
# Separate router for the standalone /risk/summary route (registered at
# the top level, not under /parcels).
summary_router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _snapshot_to_json(snapshot: RiskAssessmentSnapshot) -> str:
    """Serialize a RiskAssessmentSnapshot to a JSON string for DB storage."""
    return snapshot.model_dump_json()


def _json_to_snapshot_response(
    parcel_id_str: str,
    assessment_id: int,
    explanation_json: str,
    risk_score: int,
    risk_level: str,
    assessed_at: datetime,
) -> RiskAssessmentSnapshotResponse:
    """Deserialize the JSON explanation + assemble the API response."""
    raw: dict[str, Any] = json.loads(explanation_json)
    return RiskAssessmentSnapshotResponse(
        parcel_id=parcel_id_str,
        risk_assessment_id=assessment_id,
        overall_score=risk_score,
        risk_level=risk_level,
        confidence=raw.get("confidence", 0.0),
        dimensions=raw.get("dimensions", {}),
        assessed_at=assessed_at,
    )


# ---------------------------------------------------------------------------
# POST /parcels/{parcel_id}/risk/assess
# ---------------------------------------------------------------------------


@router.post(
    "/{parcel_id}/risk/assess",
    response_model=RiskAssessmentSnapshotResponse,
    status_code=status.HTTP_201_CREATED,
)
async def assess_parcel_risk(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Trigger a deterministic risk assessment for a parcel.

    1. Validates the parcel exists (404 if not).
    2. Runs the ``RiskEngine`` against the parcel's factual data.
    3. Persists a ``RiskAssessment`` row with the structured JSON
       explanation in the existing ``explanation`` Text column.
    4. Creates an ``AuditLog`` entry for the assessment.
    5. Synchronizes ``parcels.risk_score`` with the engine's output
       so the map (which reads ``parcels.risk_score``) reflects the
       latest assessment.
    6. All three writes (RiskAssessment + AuditLog + parcel update)
       are committed atomically — if any fails, the transaction
       rolls back.
    7. Returns the structured ``RiskAssessmentSnapshotResponse``.
    """
    # 1. Validate parcel exists
    parcel = await _get_parcel_or_404(db, parcel_id)

    # 2. Run the engine
    engine = RiskEngine(db)
    snapshot = await engine.assess(parcel_id)
    if snapshot is None:
        # Should not happen since _get_parcel_or_404 already validated
        raise not_found("Parcel", parcel_id)

    # 3. Serialize the structured explanation to JSON
    explanation_json = _snapshot_to_json(snapshot)

    # 4. Create RiskAssessment row
    ra = RiskAssessmentModel(
        parcel_id=parcel.id,
        risk_score=snapshot.overall_score,
        risk_level=snapshot.risk_level,
        explanation=explanation_json,
        assessed_at=snapshot.assessed_at,
    )
    db.add(ra)

    # 5. Flush to get the RiskAssessment.id for the AuditLog
    await db.flush()

    # 6. Create AuditLog entry (safe metadata only — no Aadhaar/PAN)
    audit_changes = json.dumps(
        {
            "parcel_id": parcel.id,
            "parcel_id_str": parcel.parcel_id,
            "overall_score": snapshot.overall_score,
            "risk_level": snapshot.risk_level,
            "confidence": snapshot.confidence,
            "triggered_by": "manual",
        }
    )
    audit = AuditLogModel(
        entity_type="risk_assessment",
        entity_id=ra.id,
        action="create",
        changes=audit_changes,
        actor="risk_engine",
    )
    db.add(audit)

    # 7. Synchronize parcels.risk_score with the engine's output.
    #    The map (Layer 2/3 ParcelLayer) reads parcels.risk_score to
    #    color parcels. The RiskEngine is authoritative; this sync makes
    #    the cached display value reflect the latest assessment.
    parcel.risk_score = snapshot.overall_score  # type: ignore[assignment]

    # 8. Generate risk alerts for qualifying findings (dimension ≥ 60).
    #    Deduplicated against existing unacknowledged alerts.
    #    Each new alert also gets an AuditLog entry.
    await generate_risk_alerts(
        db,
        parcel_id=int(parcel.id),  # type: ignore[arg-type]
        risk_assessment_id=int(ra.id),  # type: ignore[arg-type]
        snapshot=snapshot,
    )

    # 10. Commit atomically — if any write fails, rollback
    await db.commit()

    # 11. Refresh to get server-set timestamps
    await db.refresh(ra)

    # 12. Return structured response
    return _json_to_snapshot_response(
        parcel_id_str=str(parcel.parcel_id),
        assessment_id=int(ra.id),  # type: ignore[arg-type]
        explanation_json=str(ra.explanation or "{}"),
        risk_score=int(ra.risk_score),  # type: ignore[arg-type]
        risk_level=str(ra.risk_level or "unknown"),
        assessed_at=ra.assessed_at or snapshot.assessed_at,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# GET /parcels/{parcel_id}/risk/latest
# ---------------------------------------------------------------------------


@router.get(
    "/{parcel_id}/risk/latest",
    response_model=RiskAssessmentSnapshotResponse,
)
async def get_latest_risk_assessment(
    parcel_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Retrieve the most recent risk assessment for a parcel.

    Returns the structured ``RiskAssessmentSnapshotResponse`` by
    deserializing the JSON stored in the ``explanation`` column.

    Returns 404 if the parcel does not exist.
    Returns 404 if no assessment exists for the parcel.
    """
    # Validate parcel
    parcel = await _get_parcel_or_404(db, parcel_id)

    # Fetch the latest assessment (order by assessed_at DESC)
    result = await db.execute(
        select(RiskAssessmentModel)
        .where(RiskAssessmentModel.parcel_id == parcel.id)
        .order_by(RiskAssessmentModel.assessed_at.desc())
        .limit(1)
    )
    ra = result.scalar_one_or_none()
    if ra is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No risk assessment found for parcel: {parcel_id}",
        )

    return _json_to_snapshot_response(
        parcel_id_str=str(parcel.parcel_id),
        assessment_id=int(ra.id),  # type: ignore[arg-type]
        explanation_json=str(ra.explanation or "{}"),
        risk_score=int(ra.risk_score),  # type: ignore[arg-type]
        risk_level=str(ra.risk_level or "unknown"),
        assessed_at=ra.assessed_at or datetime.now(UTC),  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# GET /risk/summary
# ---------------------------------------------------------------------------


@summary_router.get("/risk/summary")
async def get_risk_summary(
    project_id: int | None = Query(None, description="Filter by project id"),
    west: float | None = Query(None, description="Viewport west longitude"),
    south: float | None = Query(None, description="Viewport south latitude"),
    east: float | None = Query(None, description="Viewport east longitude"),
    north: float | None = Query(None, description="Viewport north latitude"),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    """Return aggregated risk summary based on the LATEST assessment per parcel.

    Each parcel contributes at most once (its most recent assessment).

    Returns:
        - ``total_parcels``: count of all parcels matching the filter
        - ``total_assessed``: count of parcels with at least one assessment
        - ``unassessed_parcels``: parcels with no assessment
        - ``low``, ``medium``, ``high``, ``critical``: counts by risk level
        - ``dimension_summaries``: per-dimension average score + high-or-above count
        - ``active_alerts``: count of unacknowledged risk_* alerts
        - ``active_alerts_by_severity``: counts by severity
        - ``active_alerts_by_type``: counts by alert_type
        - ``summary``: deterministic human-readable text
        - ``bbox`` and ``project_id`` echoed from the request
    """
    from app.models.alert import Alert as AlertModel

    # Build the filtered parcel-id subquery (same semantics as GET /parcels/)
    base = select(ParcelModel.id)
    base = _apply_bbox_filter(base, west, south, east, north)
    if project_id is not None:
        base = base.where(ParcelModel.project_id == project_id)
    filtered_ids = base.subquery("filtered_parcels")

    # Count total parcels in the filter
    total_result = await db.execute(select(func.count()).select_from(filtered_ids))
    total_parcels = int(total_result.scalar() or 0)

    # Subquery: the latest assessment per parcel
    latest_ra = (
        select(
            RiskAssessmentModel.parcel_id,
            func.max(RiskAssessmentModel.assessed_at).label("max_at"),
        )
        .group_by(RiskAssessmentModel.parcel_id)
        .subquery()
    )

    # Join latest assessments with the filtered parcels
    stmt = (
        select(RiskAssessmentModel)
        .join(
            latest_ra,
            (RiskAssessmentModel.parcel_id == latest_ra.c.parcel_id)
            & (RiskAssessmentModel.assessed_at == latest_ra.c.max_at),
        )
        .where(RiskAssessmentModel.parcel_id.in_(select(filtered_ids.c.id)))
    )
    result = await db.execute(stmt)
    assessments = result.scalars().all()

    # Aggregate
    total_assessed = len(assessments)
    unassessed = total_parcels - total_assessed
    level_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    dim_scores: dict[str, list[int]] = {}

    for ra in assessments:
        level = str(ra.risk_level or "low")
        if level in level_counts:
            level_counts[level] += 1

        if ra.explanation:
            try:
                data = json.loads(str(ra.explanation))
                dims = data.get("dimensions", {})
                for dim_key, dim_data in dims.items():
                    score = dim_data.get("score", 0)
                    dim_scores.setdefault(dim_key, []).append(score)
            except (json.JSONDecodeError, TypeError):
                pass

    # Build dimension summaries
    dim_summaries: dict[str, dict[str, Any]] = {}
    for dim_key, scores in dim_scores.items():
        avg = sum(scores) / len(scores) if scores else 0
        high_or_above = sum(1 for s in scores if s >= 60)
        dim_summaries[dim_key] = {
            "average_score": round(avg, 2),
            "high_or_above_count": high_or_above,
        }

    # Active risk alerts for parcels in the filter (unacknowledged only)
    alert_stmt = select(AlertModel).where(
        AlertModel.parcel_id.in_(select(filtered_ids.c.id)),
        AlertModel.alert_type.like("risk_%"),
        AlertModel.acknowledged.is_(False),
    )
    alert_result = await db.execute(alert_stmt)
    active_alerts = alert_result.scalars().all()

    alerts_by_severity: dict[str, int] = {
        "low": 0,
        "medium": 0,
        "high": 0,
        "critical": 0,
    }
    alerts_by_type: dict[str, int] = {}
    for a in active_alerts:
        sev = str(a.severity or "medium")
        if sev in alerts_by_severity:
            alerts_by_severity[sev] += 1
        atype = str(a.alert_type)
        alerts_by_type[atype] = alerts_by_type.get(atype, 0) + 1

    # Deterministic human-readable summary
    if total_parcels == 0:
        summary_text = "No parcels in the current filter."
    elif total_assessed == 0:
        summary_text = (
            f"{total_parcels} parcel(s) in scope. "
            f"No risk assessments have been performed yet."
        )
    else:
        parts = [f"{total_assessed} of {total_parcels} parcel(s) assessed."]
        risk_parts = []
        if level_counts["critical"] > 0:
            risk_parts.append(f"{level_counts['critical']} critical")
        if level_counts["high"] > 0:
            risk_parts.append(f"{level_counts['high']} high")
        if level_counts["medium"] > 0:
            risk_parts.append(f"{level_counts['medium']} medium")
        if level_counts["low"] > 0:
            risk_parts.append(f"{level_counts['low']} low")
        if risk_parts:
            parts.append("Risk distribution: " + ", ".join(risk_parts) + ".")
        if unassessed > 0:
            parts.append(f"{unassessed} parcel(s) remain unassessed.")
        if len(active_alerts) > 0:
            parts.append(
                f"{len(active_alerts)} active risk alert(s) remain unacknowledged."
            )
        else:
            parts.append("No active risk alerts.")
        summary_text = " ".join(parts)

    bbox_echo = None
    if all(v is not None for v in (west, south, east, north)):
        bbox_echo = {
            "west": west,
            "south": south,
            "east": east,
            "north": north,
        }

    return {
        "total_parcels": total_parcels,
        "total_assessed": total_assessed,
        "unassessed_parcels": unassessed,
        "low": level_counts["low"],
        "medium": level_counts["medium"],
        "high": level_counts["high"],
        "critical": level_counts["critical"],
        "dimension_summaries": dim_summaries,
        "active_alerts": len(active_alerts),
        "active_alerts_by_severity": alerts_by_severity,
        "active_alerts_by_type": alerts_by_type,
        "summary": summary_text,
        "bbox": bbox_echo,
        "project_id": project_id,
    }
