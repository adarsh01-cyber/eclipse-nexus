"""Risk alert generation + deduplication service.

Converts qualifying risk findings (dimension score ≥ ALERT_THRESHOLD=60)
into persistent Alert records using the existing Alert model.

Deduplication: for each (parcel_id, alert_type) pair, if an
unacknowledged alert with the same alert_type already exists for the
parcel, a new alert is NOT created. This prevents duplicate alerts on
re-assessment when the underlying risk condition hasn't changed.

If the existing alert is acknowledged (officer has seen it) AND the
risk condition persists, a new alert is created — this is intentional
because the acknowledged alert represents a historical event, and the
ongoing risk needs a fresh signal.
"""

from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert as AlertModel
from app.models.audit_log import AuditLog as AuditLogModel
from app.risk.config import ALERT_THRESHOLD
from app.risk.models import RiskAssessmentSnapshot

# Map dimension → alert_type prefix
_DIMENSION_ALERT_TYPE = {
    "ownership": "risk_ownership",
    "litigation": "risk_litigation",
    "encumbrance": "risk_encumbrance",
    "mutation": "risk_mutation",
    "compensation": "risk_compensation",
    "payment": "risk_payment",
    "document": "risk_document",
    "geospatial": "risk_geospatial",
    "procedural": "risk_procedural",
}

# Map finding severity → alert severity
_SEVERITY_MAP = {
    "critical": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
    "info": "low",
}


async def generate_risk_alerts(
    db: AsyncSession,
    parcel_id: int,
    risk_assessment_id: int,
    snapshot: RiskAssessmentSnapshot,
) -> list[AlertModel]:
    """Generate alerts for qualifying risk findings.

    A finding qualifies when its parent dimension score ≥ ALERT_THRESHOLD (60).

    Deduplication: if an unacknowledged alert with the same alert_type
    already exists for this parcel, skip creation.

    Returns the list of newly created Alert objects (empty if none).
    Also creates AuditLog entries for each new alert (within the same
    transaction — the caller is responsible for committing).
    """
    created_alerts: list[AlertModel] = []

    for dim_key, dim_result in snapshot.dimensions.items():
        if dim_result.score < ALERT_THRESHOLD:
            continue  # Dimension below threshold — no alert

        alert_type = _DIMENSION_ALERT_TYPE.get(dim_key, f"risk_{dim_key}")

        # Check for existing unacknowledged alert of the same type
        existing = await db.execute(
            select(AlertModel).where(
                AlertModel.parcel_id == parcel_id,
                AlertModel.alert_type == alert_type,
                AlertModel.acknowledged.is_(False),
            )
        )
        if existing.scalar_one_or_none() is not None:
            # Unacknowledged alert already exists — don't duplicate
            continue

        # Build the alert description from the dimension's findings
        finding_lines: list[str] = []
        max_severity = "low"
        sev_rank = {"info": 0, "low": 0, "medium": 1, "high": 2, "critical": 3}
        for f in dim_result.findings:
            finding_lines.append(f"[{f.rule_id}] {f.description} ({f.points} pts)")
            if sev_rank.get(f.severity, 0) > sev_rank.get(max_severity, 0):
                max_severity = f.severity

        alert_severity = _SEVERITY_MAP.get(max_severity, "medium")

        description = (
            f"Risk assessment #{risk_assessment_id} flagged "
            f"{dim_key} risk (score {dim_result.score}/100). "
            f"Findings: {'; '.join(finding_lines) if finding_lines else 'Dimension above threshold but no individual findings.'}"
        )

        alert = AlertModel(
            parcel_id=parcel_id,
            alert_type=alert_type,
            severity=alert_severity,
            description=description,
            triggered_at=snapshot.assessed_at,
            acknowledged=False,
        )
        db.add(alert)
        await db.flush()  # Get alert.id for AuditLog

        # Create AuditLog for the alert
        alert_audit_changes = json.dumps(
            {
                "parcel_id": parcel_id,
                "alert_id": alert.id,
                "alert_type": alert_type,
                "severity": alert_severity,
                "risk_assessment_id": risk_assessment_id,
                "dimension": dim_key,
                "dimension_score": dim_result.score,
            }
        )
        alert_audit = AuditLogModel(
            entity_type="alert",
            entity_id=alert.id,
            action="create",
            changes=alert_audit_changes,
            actor="risk_engine",
        )
        db.add(alert_audit)
        created_alerts.append(alert)

    return created_alerts
