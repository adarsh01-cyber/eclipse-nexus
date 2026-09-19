"""RiskEngine — the deterministic risk assessment orchestrator.

Loads factual data for a parcel, evaluates all 9 dimensions,
collects findings, computes the weighted overall score, and returns
a ``RiskAssessmentSnapshot``.

The engine does NOT write to the database. It is pure computation.
Persistence (RiskAssessment INSERT, AuditLog INSERT) belongs to the
API layer (Layer 4 Step 3+).

Layer 5 / Step 7 — the engine now also loads persisted DocumentEvidence
for each document + their EvidenceQuality snapshots, runs them through
the ``EvidenceAdapter`` (quality-gated, provenance-preserving), and
attaches the resulting safe facts + provenance to ``ParcelFacts``.
The existing 32 rules remain unchanged. A new DOC-004 rule (the only
addition) consumes the evidence-derived facts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence.evidence_quality import EvidenceQualitySnapshot
from app.intelligence.evidence_quality_service import EvidenceQualityService
from app.models.alert import Alert as AlertModel
from app.models.award import Award as AwardModel
from app.models.document import Document as DocumentModel
from app.models.document_evidence import DocumentEvidence as DocumentEvidenceModel
from app.models.encumbrance import Encumbrance as EncumbranceModel
from app.models.litigation import LitigationCase as LitigationModel
from app.models.mutation import Mutation as MutationModel
from app.models.officer_action import OfficerAction as OfficerActionModel
from app.models.owner import Owner as OwnerModel
from app.models.parcel import Parcel as ParcelModel
from app.models.parcel_owner import ParcelOwner as ParcelOwnerModel
from app.models.payment import Payment as PaymentModel
from app.risk.config import RISK_DIMENSIONS, risk_level_from_score
from app.risk.evidence_adapter import EvidenceAdapterResult, adapt_evidence
from app.risk.models import DimensionResult, RiskAssessmentSnapshot, RiskFinding
from app.risk.rules import ParcelFacts, _clamp, evaluate_dimension


class RiskEngine:
    """Deterministic risk assessment engine.

    Usage (in the API layer):

        engine = RiskEngine(db_session)
        snapshot = await engine.assess(parcel_id)

    The snapshot is NOT persisted — the caller is responsible for
    writing it to ``risk_assessments`` if needed.
    """

    def __init__(self, db: AsyncSession):
        self._db = db

    async def assess(self, parcel_id: str) -> RiskAssessmentSnapshot | None:
        """Compute a risk assessment snapshot for a parcel.

        Returns ``None`` if the parcel does not exist.
        """
        facts = await self._collect_facts(parcel_id)
        if facts is None:
            return None

        now = datetime.now(UTC)
        return self._compute(facts, now)

    # -------------------------------------------------------------------
    # Fact collection — efficient async DB queries
    # -------------------------------------------------------------------

    async def _collect_facts(self, parcel_id_str: str) -> ParcelFacts | None:
        """Load all factual data needed for risk assessment.

        Uses a single parcel query + batched child queries to avoid N+1.
        All child records are loaded via explicit ``select()`` statements
        rather than lazy-loaded relationships.
        """
        # 1. Load the parcel itself
        parcel_result = await self._db.execute(
            select(ParcelModel).where(ParcelModel.parcel_id == parcel_id_str)
        )
        parcel = parcel_result.scalar_one_or_none()
        if parcel is None:
            return None

        pid = parcel.id

        # 2. Load all child records in parallel-ish batch (each is a
        # separate query but all use the same indexed parcel_id FK).
        parcel_owners_result = await self._db.execute(
            select(ParcelOwnerModel).where(ParcelOwnerModel.parcel_id == pid)
        )
        parcel_owners = list(parcel_owners_result.scalars().all())

        # Load the actual Owner records for the ParcelOwner rows
        owner_ids = [po.owner_id for po in parcel_owners]
        owners: list[Any] = []
        if owner_ids:
            owners_result = await self._db.execute(
                select(OwnerModel).where(OwnerModel.id.in_(owner_ids))
            )
            owners = list(owners_result.scalars().all())

        mutations_result = await self._db.execute(
            select(MutationModel).where(MutationModel.parcel_id == pid)
        )
        mutations = list(mutations_result.scalars().all())

        encumbrances_result = await self._db.execute(
            select(EncumbranceModel).where(EncumbranceModel.parcel_id == pid)
        )
        encumbrances = list(encumbrances_result.scalars().all())

        litigation_result = await self._db.execute(
            select(LitigationModel).where(LitigationModel.parcel_id == pid)
        )
        litigation_cases = list(litigation_result.scalars().all())

        awards_result = await self._db.execute(
            select(AwardModel).where(AwardModel.parcel_id == pid)
        )
        awards = list(awards_result.scalars().all())

        # Load payments for all awards of this parcel
        award_ids = [a.id for a in awards]
        payments: list[Any] = []
        if award_ids:
            payments_result = await self._db.execute(
                select(PaymentModel).where(PaymentModel.award_id.in_(award_ids))
            )
            payments = list(payments_result.scalars().all())

        documents_result = await self._db.execute(
            select(DocumentModel).where(DocumentModel.parcel_id == pid)
        )
        documents = list(documents_result.scalars().all())

        actions_result = await self._db.execute(
            select(OfficerActionModel).where(OfficerActionModel.parcel_id == pid)
        )
        officer_actions = list(actions_result.scalars().all())

        alerts_result = await self._db.execute(
            select(AlertModel).where(AlertModel.parcel_id == pid)
        )
        alerts = list(alerts_result.scalars().all())

        geometry_exists = parcel.geometry is not None

        # ------------------------------------------------------------------
        # Layer 5 / Step 7 — load persisted DocumentEvidence + quality
        # snapshots, run the EvidenceAdapter, attach safe facts +
        # provenance to ParcelFacts.
        #
        # This is the ONLY integration point between Layer 5 and Layer 4.
        # The adapter is quality-gated, provenance-preserving, and
        # deterministic. The existing 32 rules remain unchanged; only
        # the new DOC-004 rule consumes evidence_facts.
        # ------------------------------------------------------------------
        evidence_facts: dict[str, bool] | None = None
        evidence_provenance: list[dict[str, Any]] | None = None
        if documents:
            adapter_result = await self._build_evidence_facts(documents)
            if adapter_result is not None:
                evidence_facts = adapter_result.facts
                evidence_provenance = adapter_result.provenance_safe_dicts

        return ParcelFacts(
            parcel_id=int(pid),
            parcel_internal_id=int(pid),
            parcel_id_str=str(parcel.parcel_id),
            project_id=parcel.project_id,  # type: ignore[arg-type]
            owner_name=parcel.owner_name,  # type: ignore[arg-type]
            satellite_change_alert=parcel.satellite_change_alert,  # type: ignore[arg-type]
            geometry_exists=geometry_exists,
            parcel_owners=parcel_owners,
            owners=owners,
            mutations=mutations,
            encumbrances=encumbrances,
            litigation_cases=litigation_cases,
            awards=awards,
            payments=payments,
            documents=documents,
            officer_actions=officer_actions,
            alerts=alerts,
            evidence_facts=evidence_facts,
            evidence_provenance=evidence_provenance,
        )

    # -------------------------------------------------------------------
    # Computation — pure function, no DB access
    # -------------------------------------------------------------------

    def _compute(self, facts: ParcelFacts, now: datetime) -> RiskAssessmentSnapshot:
        """Compute the risk assessment snapshot from pre-loaded facts."""
        dimensions: dict[str, DimensionResult] = {}
        confidence_sum = 0.0
        confidence_count = 0

        for dim_key, dim_config in RISK_DIMENSIONS.items():
            weight = float(dim_config["weight"])

            # Evaluate the dimension
            findings: list[RiskFinding] = evaluate_dimension(dim_key, facts, now)

            # Dimension score = clamp(sum(points), 0, 100)
            raw_score = sum(f.points for f in findings)
            score = _clamp(raw_score, 0, 100)

            # Contribution = score * weight
            contribution = score * weight

            # Confidence: ratio of findings with non-empty missing_data
            # to total findings. If no findings, confidence = 1.0
            # (absence of risk is not missing data — see design §9).
            if findings:
                missing_count = sum(1 for f in findings if f.missing_data)
                dim_confidence = 1.0 - (missing_count / len(findings))
            else:
                dim_confidence = 1.0

            dimensions[dim_key] = DimensionResult(
                score=score,
                weight=weight,
                contribution=contribution,
                findings=findings,
                confidence=round(dim_confidence, 4),
            )

            confidence_sum += dim_confidence
            confidence_count += 1

        # Overall score = sum(contributions) — already weighted.
        # No need to divide by sum(weights) because weights sum to 1.0
        # and each contribution = score * weight.
        overall_score = _clamp(
            round(sum(d.contribution for d in dimensions.values())),
            0,
            100,
        )
        risk_level = risk_level_from_score(overall_score)
        overall_confidence = (
            round(confidence_sum / confidence_count, 4) if confidence_count > 0 else 0.0
        )

        # Layer 5 / Step 7 — attach safe evidence provenance if present.
        # This is purely informational — it does NOT change the score.
        evidence_provenance: dict[str, Any] | None = None
        if facts.evidence_facts is not None and facts.evidence_provenance is not None:
            evidence_provenance = {
                "facts": dict(facts.evidence_facts),
                "provenance": list(facts.evidence_provenance),
                "summary": {
                    "total_evidence_considered": len(facts.evidence_provenance),
                    "eligible_evidence_count": sum(
                        1 for p in facts.evidence_provenance if p.get("eligible")
                    ),
                    "excluded_evidence_count": sum(
                        1 for p in facts.evidence_provenance if not p.get("eligible")
                    ),
                },
            }

        return RiskAssessmentSnapshot(
            overall_score=overall_score,
            risk_level=risk_level,
            confidence=overall_confidence,
            dimensions=dimensions,
            assessed_at=now,
            evidence_provenance=evidence_provenance,
        )

    # -------------------------------------------------------------------
    # Layer 5 / Step 7 — Evidence adapter integration
    # -------------------------------------------------------------------

    async def _build_evidence_facts(
        self, documents: list[DocumentModel]
    ) -> EvidenceAdapterResult | None:
        """Load latest evidence + quality for each document, run the
        EvidenceAdapter, return the result.

        Returns None if no documents have persisted evidence.

        This is the ONLY place where Layer 5 evidence enters Layer 4.
        The adapter is quality-gated + provenance-preserving; it never
        produces a risk_score or risk_level.
        """
        if not documents:
            return None

        # 1. Load latest DocumentEvidence per document (one query).
        doc_ids = [int(d.id) for d in documents if d.id is not None]  # type: ignore[arg-type]
        if not doc_ids:
            return None

        # Get the latest evidence per document via a single query.
        # We order by document_id ASC, version DESC and pick the first
        # row per document (same pattern as EvidencePersistenceService).
        evidence_result = await self._db.execute(
            select(DocumentEvidenceModel)
            .where(DocumentEvidenceModel.document_id.in_(doc_ids))
            .order_by(
                DocumentEvidenceModel.document_id.asc(),
                DocumentEvidenceModel.version.desc(),
            )
        )
        all_evidence_rows = list(evidence_result.scalars().all())

        if not all_evidence_rows:
            return None

        # Build document_id → latest_evidence map (first row per doc wins
        # because we ordered by version DESC).
        latest_by_doc: dict[int, DocumentEvidenceModel] = {}
        for row in all_evidence_rows:
            did = int(row.document_id)  # type: ignore[arg-type]
            if did not in latest_by_doc:
                latest_by_doc[did] = row

        if not latest_by_doc:
            return None

        # 2. Compute quality snapshot for each latest evidence.
        # We use the existing EvidenceQualityService — no duplication.
        quality_service = EvidenceQualityService(self._db)
        evidence_with_quality: list[
            tuple[DocumentEvidenceModel, EvidenceQualitySnapshot | None]
        ] = []
        for ev in latest_by_doc.values():
            quality = await quality_service.get_quality_by_evidence_id(
                int(ev.id)  # type: ignore[arg-type]
            )
            evidence_with_quality.append((ev, quality))

        # 3. Run the adapter — pure function, no DB writes.
        return adapt_evidence(evidence_with_quality)
