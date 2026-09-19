"""Decision Intelligence Engine — deterministic, read-only computation.

Layer 6 / Step 2

Consumes authoritative upstream data (latest RiskAssessment, active
alerts, latest DocumentEvidence + EvidenceQuality) and produces a
``DecisionIntelligenceSnapshot``.

CRITICAL:
- NEVER calls ``RiskEngine.assess()`` — uses the persisted latest
  RiskAssessment row.
- NEVER writes to the database — read-only computation.
- NEVER recalculates risk_score, risk_level, or alerts.
- NEVER produces legal conclusions or autonomous decisions.

Determinism: same inputs → same output, always.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.decision.config import (
    BLOCKING_THRESHOLD,
    CLASSIFICATION_BLOCKING,
    CLASSIFICATION_INFORMATIONAL,
    CLASSIFICATION_REVIEW,
    ENGINE_VERSION,
    METHODOLOGY_VERSION,
    REVIEW_THRESHOLD,
    STATE_BLOCKED,
    STATE_INSUFFICIENT_INFORMATION,
    STATE_READY_FOR_REVIEW,
    STATE_REVIEW_REQUIRED,
    STATUS_INSUFFICIENT_DATA,
    STATUS_NOT_VERIFIED,
    STATUS_VERIFIED_CLEAR,
    STATUS_VERIFIED_RISK,
)
from app.decision.models import (
    AlertReference,
    BlockingCondition,
    DecisionFactor,
    DecisionIntelligenceSnapshot,
    DecisionProvenance,
    EvidenceReference,
    EvidenceSummary,
    FactorProvenance,
    RiskReference,
    UnresolvedCondition,
)
from app.intelligence.evidence_quality import EvidenceQualitySnapshot
from app.intelligence.evidence_quality_service import EvidenceQualityService
from app.models.alert import Alert as AlertModel
from app.models.document import Document as DocumentModel
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel
from app.models.officer_action import OfficerAction as OfficerActionModel
from app.models.parcel import Parcel as ParcelModel
from app.models.risk_assessment import RiskAssessment as RiskAssessmentModel

# Dimension labels for human-readable factor names
_DIMENSION_LABELS: dict[str, str] = {
    "ownership": "Ownership / Title",
    "litigation": "Litigation",
    "encumbrance": "Encumbrance",
    "mutation": "Mutation / Title Chain",
    "compensation": "Compensation",
    "payment": "Payment",
    "document": "Document / Verification",
    "geospatial": "Geospatial",
    "procedural": "Procedural / Action",
}

# Map alert_type prefix → dimension key
_ALERT_TYPE_TO_DIMENSION: dict[str, str] = {
    "risk_ownership": "ownership",
    "risk_litigation": "litigation",
    "risk_encumbrance": "encumbrance",
    "risk_mutation": "mutation",
    "risk_compensation": "compensation",
    "risk_payment": "payment",
    "risk_document": "document",
    "risk_geospatial": "geospatial",
    "risk_procedural": "procedural",
}

_SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1}


class DecisionEngine:
    """Deterministic, read-only Decision Intelligence Engine.

    Usage:
        engine = DecisionEngine(db)
        snapshot = await engine.assess("PARC001")
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    async def assess(self, parcel_id_str: str) -> DecisionIntelligenceSnapshot | None:
        """Compute a DecisionIntelligenceSnapshot for a parcel.

        Returns None if the parcel does not exist.

        The computation is READ-ONLY — no database writes.
        """
        # 1. Load parcel
        parcel_result = await self._db.execute(
            select(ParcelModel).where(ParcelModel.parcel_id == parcel_id_str)
        )
        parcel = parcel_result.scalar_one_or_none()
        if parcel is None:
            return None

        pid = int(parcel.id)  # type: ignore[arg-type]

        # 2. Load latest RiskAssessment
        ra_result = await self._db.execute(
            select(RiskAssessmentModel)
            .where(RiskAssessmentModel.parcel_id == pid)
            .order_by(RiskAssessmentModel.assessed_at.desc())
            .limit(1)
        )
        ra = ra_result.scalar_one_or_none()

        # 3. Load active (unacknowledged) alerts
        alerts_result = await self._db.execute(
            select(AlertModel)
            .where(AlertModel.parcel_id == pid, AlertModel.acknowledged.is_(False))
            .order_by(AlertModel.triggered_at.desc())
        )
        alerts = list(alerts_result.scalars().all())

        # 4. Load documents + latest evidence per document
        docs_result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.parcel_id == pid)
        )
        documents = list(docs_result.scalars().all())

        evidence_with_quality = await self._load_evidence_with_quality(documents)

        # 5. Load officer actions (procedural readiness)
        actions_result = await self._db.execute(
            select(OfficerActionModel)
            .where(OfficerActionModel.parcel_id == pid)
            .order_by(OfficerActionModel.action_date.desc())
        )
        officer_actions = list(actions_result.scalars().all())

        # 6. Deserialize RiskAssessment.explanation → snapshot dict
        ra_snapshot: dict[str, Any] | None = None
        if ra and ra.explanation:
            try:
                ra_snapshot = json.loads(str(ra.explanation))
            except (json.JSONDecodeError, TypeError):
                ra_snapshot = None

        # 7. Build decision factors
        factors = self._build_factors(
            ra_snapshot=ra_snapshot,
            alerts=alerts,
            evidence_with_quality=evidence_with_quality,
        )

        # 8. Build evidence references + summary
        evidence_refs, evidence_summary = self._build_evidence_references(
            evidence_with_quality, len(documents)
        )

        # 9. Build alert reference
        alert_ref = self._build_alert_reference(alerts)

        # 10. Build risk reference
        risk_ref = self._build_risk_reference(ra)

        # 11. Build blocking + unresolved conditions
        blocking, unresolved = self._build_conditions(
            factors=factors,
            alerts=alerts,
            ra_id=int(ra.id) if ra else None,  # type: ignore[arg-type]
        )

        # 12. Derive decision state
        decision_state = self._derive_state(
            ra_snapshot=ra_snapshot,
            factors=factors,
            alerts=alerts,
            evidence_summary=evidence_summary,
        )

        # 13. Generate summary text
        decision_summary = self._generate_summary(
            decision_state=decision_state,
            factors=factors,
            ra_snapshot=ra_snapshot,
            alerts=alerts,
            evidence_summary=evidence_summary,
        )

        # 14. Build provenance
        provenance = self._build_provenance(
            ra=ra,
            evidence_with_quality=evidence_with_quality,
            alerts=alerts,
        )

        # 15. Compute data completeness
        data_completeness = self._compute_data_completeness(
            ra_snapshot=ra_snapshot,
            documents=documents,
            evidence_with_quality=evidence_with_quality,
            officer_actions=officer_actions,
            parcel=parcel,
        )

        return DecisionIntelligenceSnapshot(
            parcel_id=str(parcel.parcel_id),
            parcel_internal_id=pid,
            generated_at=datetime.now(UTC),
            decision_state=decision_state,
            decision_summary=decision_summary,
            decision_factors=factors,
            blocking_conditions=blocking,
            unresolved_conditions=unresolved,
            supporting_evidence=evidence_refs,
            risk_reference=risk_ref,
            alert_reference=alert_ref,
            evidence_reference=evidence_summary,
            provenance=provenance,
            data_completeness=data_completeness,
            methodology_version=METHODOLOGY_VERSION,
        )

    # ------------------------------------------------------------------
    # Evidence loading (reuses existing EvidenceQualityService)
    # ------------------------------------------------------------------

    async def _load_evidence_with_quality(
        self, documents: list[DocumentModel]
    ) -> list[tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]]:
        """Load latest DocumentEvidence per document + compute quality.

        Reuses the existing EvidenceQualityService — no duplication.
        """
        if not documents:
            return []

        doc_ids = [int(d.id) for d in documents if d.id is not None]  # type: ignore[arg-type]
        if not doc_ids:
            return []

        # Load latest evidence per document (same pattern as Step 7)
        evidence_result = await self._db.execute(
            select(DocumentEvidenceModel)
            .where(DocumentEvidenceModel.document_id.in_(doc_ids))
            .order_by(
                DocumentEvidenceModel.document_id.asc(),
                DocumentEvidenceModel.version.desc(),
            )
        )
        all_rows = list(evidence_result.scalars().all())

        # Pick first row per document (highest version due to ordering)
        latest_by_doc: dict[int, DocumentEvidenceModel] = {}
        for row in all_rows:
            did = int(row.document_id)  # type: ignore[arg-type]
            if did not in latest_by_doc:
                latest_by_doc[did] = row

        if not latest_by_doc:
            return []

        # Compute quality per evidence
        quality_service = EvidenceQualityService(self._db)
        result: list[tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]] = []
        for ev in latest_by_doc.values():
            quality = await quality_service.get_quality_by_evidence_id(
                int(ev.id)  # type: ignore[arg-type]
            )
            result.append((ev, quality))
        return result

    # ------------------------------------------------------------------
    # Factor building
    # ------------------------------------------------------------------

    def _build_factors(
        self,
        ra_snapshot: dict[str, Any] | None,
        alerts: list[AlertModel],
        evidence_with_quality: list[
            tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]
        ],
    ) -> list[DecisionFactor]:
        """Map RiskEngine dimensions + alerts + evidence into DecisionFactors."""
        factors: list[DecisionFactor] = []

        dimensions: dict[str, Any] = {}
        if ra_snapshot:
            dimensions = ra_snapshot.get("dimensions", {})

        # Build a map of dimension → alert IDs
        dim_alerts: dict[str, list[int]] = {}
        for alert in alerts:
            atype = str(alert.alert_type)
            dim_key = _ALERT_TYPE_TO_DIMENSION.get(atype)
            if dim_key:
                dim_alerts.setdefault(dim_key, []).append(int(alert.id))  # type: ignore[arg-type]

        # Build evidence quality map by dimension (approximate: evidence
        # quality is per-document, not per-dimension — we use the best
        # quality across all eligible evidence)
        best_quality: str | None = None
        for _ev, q in evidence_with_quality:
            if q and q.quality_status in ("high", "medium"):
                best_quality = q.quality_status
                break
            elif (
                q
                and q.quality_status in ("low", "insufficient")
                and best_quality is None
            ):
                best_quality = q.quality_status

        # One factor per RiskEngine dimension
        for dim_key, label in _DIMENSION_LABELS.items():
            dim_data = dimensions.get(dim_key)

            if dim_data is None:
                # No RiskAssessment or dimension not in snapshot
                factors.append(
                    DecisionFactor(  # type: ignore[call-arg]  # type: ignore[call-arg]  # type: ignore[call-arg]
                        factor_key=dim_key,
                        factor_label=label,
                        classification=CLASSIFICATION_REVIEW,
                        status=STATUS_NOT_VERIFIED,
                        description=f"No risk assessment data for {label.lower()}.",
                        evidence_verified=best_quality in ("high", "medium"),
                        evidence_quality=best_quality,
                        provenance=FactorProvenance(
                            risk_dimension=dim_key,
                            alert_ids=dim_alerts.get(dim_key, []),
                        ),
                    )
                )
                continue

            score = int(dim_data.get("score", 0))
            findings: list[dict[str, Any]] = dim_data.get("findings", [])
            missing: list[str] = dim_data.get("missing_data", []) or []
            findings_count = len(findings)
            critical_count = sum(
                1 for f in findings if f.get("severity") in ("high", "critical")
            )

            # Determine factor status
            if missing:
                status = STATUS_INSUFFICIENT_DATA
            elif score >= REVIEW_THRESHOLD:
                status = STATUS_VERIFIED_RISK
            else:
                status = STATUS_VERIFIED_CLEAR

            # Determine classification
            if score >= BLOCKING_THRESHOLD:
                classification = CLASSIFICATION_BLOCKING
            elif score >= REVIEW_THRESHOLD or critical_count > 0 or missing:
                classification = CLASSIFICATION_REVIEW
            else:
                classification = CLASSIFICATION_INFORMATIONAL

            # Build description
            if classification == CLASSIFICATION_BLOCKING:
                desc = f"{label} risk score is {score} (blocking threshold: {BLOCKING_THRESHOLD})."
            elif classification == CLASSIFICATION_REVIEW:
                if missing:
                    desc = f"{label} has missing data: {', '.join(missing)}."
                else:
                    desc = f"{label} risk score is {score} (review threshold: {REVIEW_THRESHOLD})."
            else:
                desc = (
                    f"{label} risk score is {score} — no blocking or review conditions."
                )

            rule_ids = [str(f.get("rule_id", "")) for f in findings if f.get("rule_id")]

            factors.append(
                DecisionFactor(  # type: ignore[call-arg]  # type: ignore[call-arg]
                    factor_key=dim_key,
                    factor_label=label,
                    classification=classification,
                    status=status,
                    risk_score=score,
                    risk_level=(
                        ra_snapshot.get("risk_level")
                        if ra_snapshot and dim_key == "ownership"
                        else None
                    ),
                    findings_count=findings_count,
                    critical_findings=critical_count,
                    missing_data=missing,
                    evidence_verified=best_quality in ("high", "medium"),
                    evidence_quality=best_quality,
                    description=desc,
                    provenance=FactorProvenance(
                        risk_dimension=dim_key,
                        risk_findings=rule_ids,
                        alert_ids=dim_alerts.get(dim_key, []),
                    ),
                )
            )

        # Evidence coverage factor
        total_docs = len(evidence_with_quality)
        eligible_count = sum(
            1
            for _ev, q in evidence_with_quality
            if q and q.quality_status in ("high", "medium")
        )
        insufficient_count = sum(
            1
            for _ev, q in evidence_with_quality
            if q is None or q.quality_status == "insufficient"
        )

        if total_docs == 0:
            ev_status = STATUS_INSUFFICIENT_DATA
            ev_class = CLASSIFICATION_REVIEW
            ev_desc = "No persisted document evidence — cannot verify documents."
        elif insufficient_count == total_docs:
            ev_status = STATUS_INSUFFICIENT_DATA
            ev_class = CLASSIFICATION_REVIEW
            ev_desc = "All evidence is of insufficient quality."
        elif eligible_count > 0:
            ev_status = STATUS_VERIFIED_CLEAR
            ev_class = CLASSIFICATION_INFORMATIONAL
            ev_desc = f"{eligible_count} document(s) with eligible evidence."
        else:
            ev_status = STATUS_INSUFFICIENT_DATA
            ev_class = CLASSIFICATION_REVIEW
            ev_desc = "No eligible evidence (all low quality)."

        factors.append(
            DecisionFactor(  # type: ignore[call-arg]
                factor_key="evidence_coverage",
                factor_label="Evidence Coverage",
                classification=ev_class,
                status=ev_status,
                description=ev_desc,
                evidence_verified=eligible_count > 0,
                evidence_quality=best_quality,
                provenance=FactorProvenance(
                    risk_dimension=None,
                    evidence_ids=[
                        int(ev.id)  # type: ignore[arg-type]
                        for ev, _ in evidence_with_quality
                    ],
                ),
            )
        )

        # Active alerts factor
        if alerts:
            max_sev = max(
                (str(a.severity) for a in alerts),
                key=lambda s: _SEVERITY_ORDER.get(s, 0),
                default="low",
            )
            alert_class = (
                CLASSIFICATION_BLOCKING
                if max_sev == "critical"
                else CLASSIFICATION_REVIEW
            )
            alert_status = STATUS_VERIFIED_RISK
            alert_desc = f"{len(alerts)} active alert(s), max severity: {max_sev}."
        else:
            alert_class = CLASSIFICATION_INFORMATIONAL
            alert_status = STATUS_VERIFIED_CLEAR
            alert_desc = "No active alerts."

        factors.append(
            DecisionFactor(  # type: ignore[call-arg]
                factor_key="active_alerts",
                factor_label="Active Alerts",
                classification=alert_class,
                status=alert_status,
                description=alert_desc,
                evidence_verified=False,
                evidence_quality=None,
                provenance=FactorProvenance(
                    risk_dimension=None,
                    alert_ids=[int(a.id) for a in alerts],  # type: ignore[arg-type]
                ),
            )
        )

        return factors

    # ------------------------------------------------------------------
    # Evidence references + summary
    # ------------------------------------------------------------------

    def _build_evidence_references(
        self,
        evidence_with_quality: list[
            tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]
        ],
        total_documents: int,
    ) -> tuple[list[EvidenceReference], EvidenceSummary]:
        refs: list[EvidenceReference] = []
        quality_dist: dict[str, int] = {
            "high": 0,
            "medium": 0,
            "low": 0,
            "insufficient": 0,
        }
        eligible_count = 0
        confidence_sum = 0.0
        confidence_count = 0

        for ev, q in evidence_with_quality:
            q_status = q.quality_status if q else "insufficient"
            q_conf = q.quality.confidence if q else 0.0
            eligible = q_status in ("high", "medium")

            refs.append(
                EvidenceReference(
                    evidence_id=int(ev.id),  # type: ignore[arg-type]
                    document_id=int(ev.document_id),  # type: ignore[arg-type]
                    version=int(ev.version),  # type: ignore[arg-type]
                    document_type=str(ev.document_type),
                    quality_status=q_status,
                    confidence=q_conf,
                    eligible=eligible,
                )
            )

            if q_status in quality_dist:
                quality_dist[q_status] += 1
            if eligible:
                eligible_count += 1
            confidence_sum += q_conf
            confidence_count += 1

        avg_conf = (
            round(confidence_sum / confidence_count, 4) if confidence_count > 0 else 0.0
        )

        summary = EvidenceSummary(
            total_documents=total_documents,
            documents_with_evidence=len(evidence_with_quality),
            documents_with_eligible_evidence=eligible_count,
            average_confidence=avg_conf,
            quality_distribution=quality_dist,
        )
        return refs, summary

    # ------------------------------------------------------------------
    # Alert reference
    # ------------------------------------------------------------------

    def _build_alert_reference(self, alerts: list[AlertModel]) -> AlertReference:
        if not alerts:
            return AlertReference(
                active_alert_count=0,
                alert_types=[],
                max_severity=None,
            )

        max_sev = max(
            (str(a.severity) for a in alerts),
            key=lambda s: _SEVERITY_ORDER.get(s, 0),
            default=None,
        )
        return AlertReference(
            active_alert_count=len(alerts),
            alert_types=list({str(a.alert_type) for a in alerts}),
            max_severity=max_sev,
        )

    # ------------------------------------------------------------------
    # Risk reference
    # ------------------------------------------------------------------

    def _build_risk_reference(
        self, ra: RiskAssessmentModel | None
    ) -> RiskReference | None:
        if ra is None:
            return None
        return RiskReference(
            risk_assessment_id=int(ra.id),  # type: ignore[arg-type]
            risk_score=int(ra.risk_score),  # type: ignore[arg-type]
            risk_level=str(ra.risk_level or "unknown"),
            confidence=0.0,  # Will be filled from snapshot if available
            assessed_at=ra.assessed_at,  # type: ignore[arg-type]
        )

    # ------------------------------------------------------------------
    # Blocking + unresolved conditions
    # ------------------------------------------------------------------

    def _build_conditions(
        self,
        factors: list[DecisionFactor],
        alerts: list[AlertModel],
        ra_id: int | None,
    ) -> tuple[list[BlockingCondition], list[UnresolvedCondition]]:
        blocking: list[BlockingCondition] = []
        unresolved: list[UnresolvedCondition] = []

        for f in factors:
            if f.classification == CLASSIFICATION_BLOCKING:
                blocking.append(
                    BlockingCondition(
                        condition=f.factor_key,
                        source="risk_assessment",
                        detail=f.description,
                        risk_assessment_id=ra_id,
                    )
                )
            elif f.classification == CLASSIFICATION_REVIEW:
                unresolved.append(
                    UnresolvedCondition(
                        condition=f.factor_key,
                        source=(
                            "risk_assessment"
                            if f.risk_score is not None
                            else "evidence"
                        ),
                        detail=f.description,
                        risk_assessment_id=ra_id,
                    )
                )

        # Critical alerts → blocking
        for alert in alerts:
            if str(alert.severity) == "critical":
                blocking.append(
                    BlockingCondition(
                        condition=str(alert.alert_type),
                        source="alert",
                        detail=str(alert.description or alert.alert_type),
                        alert_id=int(alert.id),  # type: ignore[arg-type]
                    )
                )

        return blocking, unresolved

    # ------------------------------------------------------------------
    # Decision state derivation (deterministic precedence)
    # ------------------------------------------------------------------

    def _derive_state(
        self,
        ra_snapshot: dict[str, Any] | None,
        factors: list[DecisionFactor],
        alerts: list[AlertModel],
        evidence_summary: EvidenceSummary,
    ) -> str:
        # 1. BLOCKED: any blocking factor OR critical alert
        has_blocking = any(f.classification == CLASSIFICATION_BLOCKING for f in factors)
        has_critical_alert = any(str(a.severity) == "critical" for a in alerts)
        if has_blocking or has_critical_alert:
            return STATE_BLOCKED

        # 2. INSUFFICIENT_INFORMATION: no RiskAssessment OR no evidence OR all insufficient
        if ra_snapshot is None:
            return STATE_INSUFFICIENT_INFORMATION

        if evidence_summary.documents_with_evidence == 0:
            return STATE_INSUFFICIENT_INFORMATION

        # Check if all evidence is insufficient
        all_insufficient = (
            evidence_summary.documents_with_evidence > 0
            and evidence_summary.documents_with_eligible_evidence == 0
            and evidence_summary.quality_distribution.get("insufficient", 0)
            == evidence_summary.documents_with_evidence
        )
        if all_insufficient:
            return STATE_INSUFFICIENT_INFORMATION

        # 3. REVIEW_REQUIRED: any review factor OR active alerts
        has_review = any(f.classification == CLASSIFICATION_REVIEW for f in factors)
        has_active_alerts = len(alerts) > 0
        if has_review or has_active_alerts:
            return STATE_REVIEW_REQUIRED

        # 4. READY_FOR_REVIEW
        return STATE_READY_FOR_REVIEW

    # ------------------------------------------------------------------
    # Summary text generation (neutral, evidence-backed)
    # ------------------------------------------------------------------

    def _generate_summary(
        self,
        decision_state: str,
        factors: list[DecisionFactor],
        ra_snapshot: dict[str, Any] | None,
        alerts: list[AlertModel],
        evidence_summary: EvidenceSummary,
    ) -> str:
        if decision_state == STATE_BLOCKED:
            blocking = [
                f for f in factors if f.classification == CLASSIFICATION_BLOCKING
            ]
            critical_alerts = [a for a in alerts if str(a.severity) == "critical"]
            parts: list[str] = []
            if blocking:
                parts.append(
                    "Blocking condition: "
                    + "; ".join(f.description for f in blocking[:3])
                )
            if critical_alerts:
                parts.append(f"Critical active alert: {critical_alerts[0].alert_type}")
            return ". ".join(parts) + "." if parts else "Blocking condition detected."

        if decision_state == STATE_INSUFFICIENT_INFORMATION:
            if ra_snapshot is None:
                return "Information incomplete because: no risk assessment has been performed."
            if evidence_summary.documents_with_evidence == 0:
                return "Information incomplete because: no persisted document evidence."
            return "Information incomplete because: all evidence is of insufficient quality."

        if decision_state == STATE_REVIEW_REQUIRED:
            review_factors = [
                f for f in factors if f.classification == CLASSIFICATION_REVIEW
            ]
            reasons: list[str] = []
            if review_factors:
                reasons.append(
                    "Review required because: "
                    + "; ".join(f.description for f in review_factors[:3])
                )
            if alerts:
                reasons.append(f"{len(alerts)} active alert(s) require review")
            return ". ".join(reasons) + "." if reasons else "Review required."

        # READY_FOR_REVIEW
        return "Verified conditions currently indicate: all risk dimensions below review threshold, no active alerts, eligible evidence available."

    # ------------------------------------------------------------------
    # Provenance
    # ------------------------------------------------------------------

    def _build_provenance(
        self,
        ra: RiskAssessmentModel | None,
        evidence_with_quality: list[
            tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]
        ],
        alerts: list[AlertModel],
    ) -> DecisionProvenance:
        ev_ids = [int(ev.id) for ev, _ in evidence_with_quality]  # type: ignore[arg-type]
        ev_versions = {
            str(int(ev.id)): int(ev.version)  # type: ignore[arg-type]
            for ev, _ in evidence_with_quality
        }
        alert_ids = [int(a.id) for a in alerts]  # type: ignore[arg-type]

        return DecisionProvenance(
            risk_assessment_id=int(ra.id) if ra else None,  # type: ignore[arg-type]
            risk_assessment_assessed_at=ra.assessed_at if ra else None,  # type: ignore[arg-type]
            evidence_ids_considered=ev_ids,
            evidence_versions=ev_versions,
            alert_ids=alert_ids,
            methodology_version=METHODOLOGY_VERSION,
            engine_version=ENGINE_VERSION,
        )

    # ------------------------------------------------------------------
    # Data completeness (deterministic, transparent)
    # ------------------------------------------------------------------

    def _compute_data_completeness(
        self,
        ra_snapshot: dict[str, Any] | None,
        documents: list[DocumentModel],
        evidence_with_quality: list[
            tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]
        ],
        officer_actions: list[OfficerActionModel],
        parcel: ParcelModel,
    ) -> float:
        """Compute a deterministic 0.0–1.0 data-completeness score.

        Formula (DOCUMENTED — transparent, no probabilistic model):

        5 binary checks, each worth 0.2:
          1. RiskAssessment exists?       (0.2 if yes)
          2. Has documents?               (0.2 if yes)
          3. Has persisted evidence?       (0.2 if yes)
          4. Has eligible evidence?        (0.2 if yes)
          5. Has officer actions?          (0.2 if yes)

        Returns the sum (0.0 to 1.0).
        Same data → same score, always.
        """
        score = 0.0
        if ra_snapshot is not None:
            score += 0.2
        if len(documents) > 0:
            score += 0.2
        if len(evidence_with_quality) > 0:
            score += 0.2
        if any(
            q and q.quality_status in ("high", "medium")
            for _ev, q in evidence_with_quality
        ):
            score += 0.2
        if len(officer_actions) > 0:
            score += 0.2
        return round(score, 2)
