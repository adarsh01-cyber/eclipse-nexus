"""Risk dimension evaluators — the 32 deterministic rules.

Each evaluator is a standalone function that receives a ``ParcelFacts``
dataclass (pre-loaded factual data) and returns a list of ``RiskFinding``
objects. The engine collects findings from all 9 evaluators, then
computes dimension scores and the weighted overall score.

Architecture: fact collection (in ``engine.py``) is separated from
rule evaluation (here) so the rules can be unit-tested with synthetic
facts without a database.

Authoritative rules: docs/LAYER4_RISK_ENGINE_DESIGN.md §5.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.risk.config import (
    LONG_PENDING_LITIGATION_DAYS,
    PAYMENT_DELAY_DAYS,
    RECENT_MUTATION_DAYS,
    SHARE_SUM_TOLERANCE,
    STALE_ACTION_DAYS,
)
from app.risk.models import RiskFinding

# ---------------------------------------------------------------------------
# Fact container — pre-loaded factual data for one parcel
# ---------------------------------------------------------------------------


class ParcelFacts:
    """Container for all factual data needed by the risk engine.

    Populated by ``RiskEngine._collect_facts()`` from efficient async
    DB queries. Passed to each dimension evaluator.

    IMPORTANT: ``owner_records`` contains the ORM Owner objects so the
    evaluators can check ``aadhaar_number`` / ``pan_number`` presence.
    The evaluators must NEVER put the actual ID values into ``evidence``;
    they use boolean flags like ``aadhaar_present`` instead.

    Layer 5 / Step 7 — two new optional attributes for evidence-derived
    facts + provenance. The existing 32 rules do NOT read these; only
    the new DOC-004 rule (added in Step 7) consults them. This preserves
    backward compatibility — ``ParcelFacts`` constructed without evidence
    behaves identically to Layer 4.
    """

    def __init__(
        self,
        parcel_id: int,
        parcel_internal_id: int,
        parcel_id_str: str,
        project_id: int | None,
        owner_name: str | None,
        satellite_change_alert: bool | None,
        geometry_exists: bool,
        parcel_owners: list[Any],  # list[ParcelOwner ORM objects]
        owners: list[Any],  # list[Owner ORM objects]
        mutations: list[Any],  # list[Mutation ORM objects]
        encumbrances: list[Any],  # list[Encumbrance ORM objects]
        litigation_cases: list[Any],  # list[LitigationCase ORM objects]
        awards: list[Any],  # list[Award ORM objects]
        payments: list[Any],  # list[Payment ORM objects (flattened across awards)]
        documents: list[Any],  # list[Document ORM objects]
        officer_actions: list[Any],  # list[OfficerAction ORM objects]
        alerts: list[Any],  # list[Alert ORM objects]
        # Layer 5 / Step 7 — evidence adapter output (optional).
        # When None, the engine behaves identically to Layer 4.
        evidence_facts: dict[str, bool] | None = None,
        evidence_provenance: list[dict[str, Any]] | None = None,
    ):
        self.parcel_id = parcel_id
        self.parcel_internal_id = parcel_internal_id
        self.parcel_id_str = parcel_id_str
        self.project_id = project_id
        self.owner_name = owner_name
        self.satellite_change_alert = satellite_change_alert
        self.geometry_exists = geometry_exists
        self.parcel_owners = parcel_owners
        self.owners = owners
        self.mutations = mutations
        self.encumbrances = encumbrances
        self.litigation_cases = litigation_cases
        self.awards = awards
        self.payments = payments
        self.documents = documents
        self.officer_actions = officer_actions
        self.alerts = alerts
        # Layer 5 / Step 7
        self.evidence_facts = evidence_facts
        self.evidence_provenance = evidence_provenance


# ---------------------------------------------------------------------------
# Helper: clamp
# ---------------------------------------------------------------------------


def _clamp(value: int, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, value))


def _days_since(d: date | datetime | None, now: datetime) -> int | None:
    """Return days between ``d`` and ``now``, or None if ``d`` is None."""
    if d is None:
        return None
    # Convert date to datetime at midnight UTC for comparison
    if isinstance(d, datetime):
        delta = now - d
    else:
        delta = now.date() - d
    return delta.days


def _to_decimal(val: Any) -> Decimal | None:
    """Safely convert a value to Decimal, returning None on failure."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except Exception:  # noqa: BLE001
        return None


# ===========================================================================
# DIMENSION 1: OWNERSHIP RISK (OWN-001 through OWN-005)
# ===========================================================================


def evaluate_ownership(facts: ParcelFacts) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    owner_count = len(facts.parcel_owners)
    missing: list[str] = []

    # OWN-001: >3 owners → 60 points
    if owner_count > 3:
        findings.append(
            RiskFinding(
                dimension="ownership",
                rule_id="OWN-001",
                severity="high",
                points=60,
                description=f"Parcel has {owner_count} owners — potential ownership dispute",
                evidence={"owner_count": owner_count},
                missing_data=missing,
            )
        )

    # OWN-002: 0 owners → 80 points
    if owner_count == 0:
        findings.append(
            RiskFinding(
                dimension="ownership",
                rule_id="OWN-002",
                severity="critical",
                points=80,
                description="No owners recorded — title unclear",
                evidence={"owner_count": 0},
                missing_data=["parcel_owners"],
            )
        )

    # OWN-003: shares sum != 100 → 50 points
    if owner_count > 0:
        total_share = Decimal(0)
        for po in facts.parcel_owners:
            share = _to_decimal(getattr(po, "share_percentage", None))
            if share is not None:
                total_share += share
            else:
                missing.append("share_percentage")
        # Check if sum deviates from 100 by more than the tolerance
        if abs(total_share - Decimal(100)) > Decimal(str(SHARE_SUM_TOLERANCE)):
            findings.append(
                RiskFinding(
                    dimension="ownership",
                    rule_id="OWN-003",
                    severity="high",
                    points=50,
                    description=(
                        f"Ownership shares sum to {total_share}% — "
                        f"incomplete or conflicting ownership"
                    ),
                    evidence={
                        "owner_count": owner_count,
                        "total_share_percentage": float(total_share),
                    },
                    missing_data=missing,
                )
            )

    # OWN-004: any owner with null aadhaar AND null pan → 30 points
    unverified_owners: list[dict[str, Any]] = []
    for owner in facts.owners:
        aadhaar = getattr(owner, "aadhaar_number", None)
        pan = getattr(owner, "pan_number", None)
        if not aadhaar and not pan:
            unverified_owners.append(
                {
                    "owner_name": getattr(owner, "name", "Unknown"),
                    "aadhaar_present": bool(aadhaar),
                    "pan_present": bool(pan),
                }
            )
    if unverified_owners:
        findings.append(
            RiskFinding(
                dimension="ownership",
                rule_id="OWN-004",
                severity="medium",
                points=30,
                description=(
                    f"{len(unverified_owners)} owner(s) have no government ID verified"
                ),
                evidence={"unverified_owners": unverified_owners},
                missing_data=(
                    ["aadhaar_number", "pan_number"] if unverified_owners else []
                ),
            )
        )

    # OWN-005: parcels.owner_name is null → 25 points
    if facts.owner_name is None:
        findings.append(
            RiskFinding(
                dimension="ownership",
                rule_id="OWN-005",
                severity="medium",
                points=25,
                description="Owner name not recorded on parcel",
                evidence={"owner_name_present": False},
                missing_data=["owner_name"],
            )
        )

    return findings


# ===========================================================================
# DIMENSION 2: LITIGATION RISK (LIT-001 through LIT-004)
# ===========================================================================


def evaluate_litigation(facts: ParcelFacts, now: datetime) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    cases = facts.litigation_cases
    pending = [c for c in cases if getattr(c, "status", None) == "pending"]
    disposed = [c for c in cases if getattr(c, "status", None) == "disposed"]

    # LIT-001: ≥2 pending cases → 90 points
    if len(pending) >= 2:
        findings.append(
            RiskFinding(
                dimension="litigation",
                rule_id="LIT-001",
                severity="critical",
                points=90,
                description=f"{len(pending)} pending court cases",
                evidence={
                    "pending_count": len(pending),
                    "case_numbers": [getattr(c, "case_number", "") for c in pending],
                },
            )
        )

    # LIT-002: exactly 1 pending case → 60 points
    elif len(pending) == 1:
        c = pending[0]
        findings.append(
            RiskFinding(
                dimension="litigation",
                rule_id="LIT-002",
                severity="high",
                points=60,
                description=f"1 pending court case: {getattr(c, 'case_number', '')}",
                evidence={
                    "pending_count": 1,
                    "case_number": getattr(c, "case_number", ""),
                },
            )
        )

    # LIT-003: disposed case → -10 points (risk reduction)
    if disposed:
        findings.append(
            RiskFinding(
                dimension="litigation",
                rule_id="LIT-003",
                severity="info",
                points=-10,
                description=f"Previous case disposed (risk reduction) — {len(disposed)} case(s)",
                evidence={"disposed_count": len(disposed)},
            )
        )

    # LIT-004: pending case >730 days old → +20 points
    for c in pending:
        filed = getattr(c, "filed_date", None)
        days = _days_since(filed, now)
        if days is not None and days > LONG_PENDING_LITIGATION_DAYS:
            findings.append(
                RiskFinding(
                    dimension="litigation",
                    rule_id="LIT-004",
                    severity="high",
                    points=20,
                    description=(
                        f"Case {getattr(c, 'case_number', '')} pending for >2 years "
                        f"({days} days)"
                    ),
                    evidence={
                        "case_number": getattr(c, "case_number", ""),
                        "days_pending": days,
                    },
                )
            )
            break  # Only fire once per parcel

    return findings


# ===========================================================================
# DIMENSION 3: ENCUMBRANCE RISK (ENC-001 through ENC-004)
# ===========================================================================


def evaluate_encumbrance(facts: ParcelFacts) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    active = [e for e in facts.encumbrances if getattr(e, "status", None) == "active"]

    # ENC-001: ≥2 active encumbrances → 70 points
    if len(active) >= 2:
        findings.append(
            RiskFinding(
                dimension="encumbrance",
                rule_id="ENC-001",
                severity="high",
                points=70,
                description=f"{len(active)} active encumbrances",
                evidence={
                    "active_count": len(active),
                    "types": [getattr(e, "encumbrance_type", "") for e in active],
                },
            )
        )

    # ENC-002: exactly 1 active encumbrance → 40 points
    elif len(active) == 1:
        e = active[0]
        findings.append(
            RiskFinding(
                dimension="encumbrance",
                rule_id="ENC-002",
                severity="medium",
                points=40,
                description=f"1 active encumbrance: {getattr(e, 'encumbrance_type', '')}",
                evidence={
                    "active_count": 1,
                    "encumbrance_type": getattr(e, "encumbrance_type", ""),
                },
            )
        )

    # ENC-003: active lien → +20 points
    has_lien = any(getattr(e, "encumbrance_type", "") == "lien" for e in active)
    if has_lien:
        findings.append(
            RiskFinding(
                dimension="encumbrance",
                rule_id="ENC-003",
                severity="high",
                points=20,
                description="Active lien (court-ordered)",
                evidence={"has_active_lien": True},
            )
        )

    # ENC-004: encumbrance amount > award amount → +15 points
    if active and facts.awards:
        award_amount = _to_decimal(getattr(facts.awards[0], "award_amount", None))
        for e in active:
            enc_amount = _to_decimal(getattr(e, "amount", None))
            if (
                enc_amount is not None
                and award_amount is not None
                and enc_amount > award_amount
            ):
                findings.append(
                    RiskFinding(
                        dimension="encumbrance",
                        rule_id="ENC-004",
                        severity="medium",
                        points=15,
                        description="Encumbrance exceeds award amount",
                        evidence={
                            "encumbrance_amount": float(enc_amount),
                            "award_amount": float(award_amount),
                        },
                    )
                )
                break

    return findings


# ===========================================================================
# DIMENSION 4: MUTATION / TITLE-CHAIN RISK (MUT-001 through MUT-004)
# ===========================================================================


def evaluate_mutation(facts: ParcelFacts, now: datetime) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    muts = facts.mutations
    count = len(muts)

    # MUT-001: ≥4 mutations → 60 points
    if count >= 4:
        findings.append(
            RiskFinding(
                dimension="mutation",
                rule_id="MUT-001",
                severity="high",
                points=60,
                description=f"{count} mutations — title chain is complex",
                evidence={"mutation_count": count},
            )
        )

    # MUT-002: recent mutation within 365 days → 35 points
    for m in muts:
        mdate = getattr(m, "mutation_date", None)
        days = _days_since(mdate, now)
        if days is not None and 0 <= days <= RECENT_MUTATION_DAYS:
            findings.append(
                RiskFinding(
                    dimension="mutation",
                    rule_id="MUT-002",
                    severity="medium",
                    points=35,
                    description=f"Recent mutation within 1 year ({days} days ago)",
                    evidence={
                        "mutation_date": str(mdate),
                        "days_since": days,
                        "mutation_type": getattr(m, "mutation_type", ""),
                    },
                )
            )
            break  # Only fire once per parcel

    # MUT-003: unverified mutation (no document_ref) → 30 points
    unverified = [m for m in muts if not getattr(m, "document_ref", None)]
    if unverified:
        findings.append(
            RiskFinding(
                dimension="mutation",
                rule_id="MUT-003",
                severity="medium",
                points=30,
                description=(
                    f"{len(unverified)} unverified mutation(s) (no document reference)"
                ),
                evidence={"unverified_count": len(unverified)},
                missing_data=["document_ref"],
            )
        )

    # MUT-004: title chain gap — to_owner of mutation N != from_owner of N+1
    if count >= 2:
        sorted_muts = sorted(muts, key=lambda m: getattr(m, "mutation_date", date.min))
        for i in range(len(sorted_muts) - 1):
            to_owner = getattr(sorted_muts[i], "to_owner", None)
            from_owner = getattr(sorted_muts[i + 1], "from_owner", None)
            if to_owner and from_owner and to_owner != from_owner:
                findings.append(
                    RiskFinding(
                        dimension="mutation",
                        rule_id="MUT-004",
                        severity="high",
                        points=45,
                        description="Title chain gap detected",
                        evidence={
                            "gap_after_mutation_index": i,
                            "expected_owner": to_owner,
                            "actual_owner": from_owner,
                        },
                    )
                )
                break  # Only fire once per parcel

    return findings


# ===========================================================================
# DIMENSION 5: COMPENSATION RISK (CMP-001 through CMP-003)
# ===========================================================================


def evaluate_compensation(facts: ParcelFacts) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    awards = facts.awards

    # CMP-001: no award AND parcel has a project_id → 40 points
    if len(awards) == 0 and facts.project_id is not None:
        findings.append(
            RiskFinding(
                dimension="compensation",
                rule_id="CMP-001",
                severity="medium",
                points=40,
                description="No acquisition award issued yet",
                evidence={"project_id": facts.project_id, "award_count": 0},
            )
        )

    # CMP-002: award amount is null or zero → 50 points
    if awards:
        award = awards[0]
        amount = _to_decimal(getattr(award, "award_amount", None))
        if amount is None or amount == 0:
            findings.append(
                RiskFinding(
                    dimension="compensation",
                    rule_id="CMP-002",
                    severity="high",
                    points=50,
                    description="Award amount not determined",
                    evidence={"award_amount": float(amount) if amount else None},
                    missing_data=["award_amount"] if amount is None else [],
                )
            )

    # CMP-003: award status = 'contested' → 60 points
    if awards:
        award = awards[0]
        status = getattr(award, "status", "")
        if status == "contested":
            findings.append(
                RiskFinding(
                    dimension="compensation",
                    rule_id="CMP-003",
                    severity="high",
                    points=60,
                    description="Award is contested",
                    evidence={"award_status": status},
                )
            )

    return findings


# ===========================================================================
# DIMENSION 6: PAYMENT RISK (PAY-001 through PAY-004)
# ===========================================================================


def evaluate_payment(facts: ParcelFacts, now: datetime) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    awards = facts.awards
    payments = facts.payments

    if not awards:
        return findings  # No award → no payment risk

    award = awards[0]
    award_amount = _to_decimal(getattr(award, "award_amount", None))
    award_status = getattr(award, "status", "")
    award_date = getattr(award, "award_date", None)

    # PAY-001: no payments AND award is issued → 70 points
    if len(payments) == 0 and award_status == "issued":
        findings.append(
            RiskFinding(
                dimension="payment",
                rule_id="PAY-001",
                severity="high",
                points=70,
                description="No payments made against issued award",
                evidence={
                    "payment_count": 0,
                    "award_status": award_status,
                },
            )
        )

    # PAY-002: partial payment (sum < award_amount) → 45 points
    if payments and award_amount is not None and award_amount > 0:
        total_paid = Decimal(0)
        for p in payments:
            pamount = _to_decimal(getattr(p, "amount", None))
            if pamount is not None:
                total_paid += pamount
        if total_paid < award_amount:
            ratio = float(total_paid / award_amount) if award_amount > 0 else 0
            findings.append(
                RiskFinding(
                    dimension="payment",
                    rule_id="PAY-002",
                    severity="medium",
                    points=45,
                    description=f"Partial payment: {ratio * 100:.0f}% of award disbursed",
                    evidence={
                        "total_paid": float(total_paid),
                        "award_amount": float(award_amount),
                        "payment_ratio": ratio,
                    },
                )
            )

    # PAY-003: pending payments → 35 points
    pending_payments = [p for p in payments if getattr(p, "status", None) == "pending"]
    if pending_payments:
        findings.append(
            RiskFinding(
                dimension="payment",
                rule_id="PAY-003",
                severity="medium",
                points=35,
                description=f"{len(pending_payments)} payment(s) pending",
                evidence={"pending_payment_count": len(pending_payments)},
            )
        )

    # PAY-004: payment delay >180 days AND paid < awarded → +20 points
    if award_date and payments:
        total_paid = Decimal(0)
        for p in payments:
            pamount = _to_decimal(getattr(p, "amount", None))
            if pamount is not None:
                total_paid += pamount
        if award_amount is not None and total_paid < award_amount:
            days = _days_since(award_date, now)
            if days is not None and days > PAYMENT_DELAY_DAYS:
                findings.append(
                    RiskFinding(
                        dimension="payment",
                        rule_id="PAY-004",
                        severity="high",
                        points=20,
                        description=f"Payment delay >6 months ({days} days since award)",
                        evidence={
                            "days_since_award": days,
                            "total_paid": float(total_paid),
                            "award_amount": float(award_amount),
                        },
                    )
                )

    return findings


# ===========================================================================
# DIMENSION 7: DOCUMENT / VERIFICATION RISK (DOC-001 through DOC-003)
# ===========================================================================


def evaluate_document(facts: ParcelFacts) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    docs = facts.documents

    # DOC-001: no documents → 60 points
    if len(docs) == 0:
        findings.append(
            RiskFinding(
                dimension="document",
                rule_id="DOC-001",
                severity="high",
                points=60,
                description="No documents attached",
                evidence={"document_count": 0},
                missing_data=["documents"],
            )
        )

    # DOC-002: no title_deed → 35 points
    has_title_deed = any(getattr(d, "document_type", "") == "title_deed" for d in docs)
    if docs and not has_title_deed:
        findings.append(
            RiskFinding(
                dimension="document",
                rule_id="DOC-002",
                severity="medium",
                points=35,
                description="No title deed on file",
                evidence={
                    "document_count": len(docs),
                    "has_title_deed": False,
                },
            )
        )

    # DOC-003: document with null/empty file_ref → 15 points
    missing_ref = [d for d in docs if not getattr(d, "file_ref", None)]
    if missing_ref:
        findings.append(
            RiskFinding(
                dimension="document",
                rule_id="DOC-003",
                severity="low",
                points=15,
                description=f"{len(missing_ref)} document(s) with missing file reference",
                evidence={"missing_ref_count": len(missing_ref)},
                missing_data=["file_ref"],
            )
        )

    # -----------------------------------------------------------------------
    # Layer 5 / Step 7 — DOC-004: evidence-informed verification finding.
    #
    # This is the ONLY new rule added by Step 7. It consumes the
    # evidence-derived facts produced by the EvidenceAdapter (quality-gated,
    # provenance-preserving). It does NOT change any existing rule.
    #
    # DESIGN:
    # - If eligible evidence confirms the title_deed's owner_name field
    #   was extracted (high or medium quality), this is a SMALL positive
    #   signal (-5 points, severity=info) — i.e. the title is verifiable
    #   from the persisted evidence.
    # - If NO eligible evidence exists for any document, the rule does
    #   NOT fire (absence of evidence is NOT evidence of absence).
    # - The rule NEVER raises risk based on low/insufficient quality.
    # - Provenance is recorded in the finding's evidence dict (safe
    #   metadata only — no raw OCR, no Aadhaar/PAN).
    # -----------------------------------------------------------------------
    evidence_facts = getattr(facts, "evidence_facts", None)
    if evidence_facts:
        # Check if any evidence-derived fact confirms owner_name presence
        owner_name_verified = evidence_facts.get("evidence_owner_name_present", False)
        survey_verified = evidence_facts.get("evidence_survey_number_present", False)
        verified_count = sum(1 for v in evidence_facts.values() if v)

        if owner_name_verified and survey_verified:
            # Both key title fields verified from persisted evidence —
            # small positive signal.
            findings.append(
                RiskFinding(
                    dimension="document",
                    rule_id="DOC-004",
                    severity="info",
                    points=-5,
                    description=(
                        "Title-deed evidence verified owner_name and "
                        "survey_number from persisted document evidence "
                        f"({verified_count} evidence-derived facts confirmed)"
                    ),
                    evidence={
                        "evidence_owner_name_present": True,
                        "evidence_survey_number_present": True,
                        "evidence_facts_count": verified_count,
                        # Safe provenance — no raw values
                        "evidence_source": "document_evidence_adapter",
                    },
                )
            )

    return findings


# ===========================================================================
# DIMENSION 8: GEOSPATIAL RISK (GEO-001 through GEO-003)
# ===========================================================================


def evaluate_geospatial(facts: ParcelFacts) -> list[RiskFinding]:
    findings: list[RiskFinding] = []

    # GEO-001: satellite_change_alert = true → 60 points
    if facts.satellite_change_alert is True:
        findings.append(
            RiskFinding(
                dimension="geospatial",
                rule_id="GEO-001",
                severity="high",
                points=60,
                description="Satellite change detected",
                evidence={"satellite_change_alert": True},
            )
        )

    # GEO-002: no geometry → 40 points
    if not facts.geometry_exists:
        findings.append(
            RiskFinding(
                dimension="geospatial",
                rule_id="GEO-002",
                severity="medium",
                points=40,
                description="Parcel has no mapped geometry",
                evidence={"geometry_present": False},
                missing_data=["geometry"],
            )
        )

    # GEO-003: unacknowledged spatial alerts → 35 points
    spatial_alert_types = {"satellite_change", "boundary_dispute", "encroachment"}
    unack_spatial = [
        a
        for a in facts.alerts
        if not getattr(a, "acknowledged", False)
        and getattr(a, "alert_type", "") in spatial_alert_types
    ]
    if unack_spatial:
        findings.append(
            RiskFinding(
                dimension="geospatial",
                rule_id="GEO-003",
                severity="medium",
                points=35,
                description=f"{len(unack_spatial)} unacknowledged spatial alert(s)",
                evidence={
                    "unacknowledged_alert_count": len(unack_spatial),
                    "alert_types": [
                        getattr(a, "alert_type", "") for a in unack_spatial
                    ],
                },
            )
        )

    return findings


# ===========================================================================
# DIMENSION 9: PROCEDURAL / ACTION RISK (PRO-001 through PRO-003)
# ===========================================================================


def evaluate_procedural(facts: ParcelFacts, now: datetime) -> list[RiskFinding]:
    findings: list[RiskFinding] = []
    actions = facts.officer_actions
    has_award = len(facts.awards) > 0

    # PRO-001: no actions AND has award → 40 points
    if len(actions) == 0 and has_award:
        findings.append(
            RiskFinding(
                dimension="procedural",
                rule_id="PRO-001",
                severity="medium",
                points=40,
                description="No officer actions recorded despite active acquisition",
                evidence={"action_count": 0, "has_award": True},
            )
        )

    # PRO-002: no action in 90+ days → 35 points
    if actions:
        action_dates = [
            d for a in actions if (d := getattr(a, "action_date", None)) is not None
        ]
        latest_date: datetime | None = max(action_dates) if action_dates else None
        if latest_date is not None:
            days = _days_since(latest_date, now)
            if days is not None and days > STALE_ACTION_DAYS:
                findings.append(
                    RiskFinding(
                        dimension="procedural",
                        rule_id="PRO-002",
                        severity="medium",
                        points=35,
                        description=f"No officer action in {days} days",
                        evidence={"days_since_last_action": days},
                    )
                )

    # PRO-003: no 'decision' action AND has award → 30 points
    has_decision = any(getattr(a, "action_type", "") == "decision" for a in actions)
    if not has_decision and has_award:
        findings.append(
            RiskFinding(
                dimension="procedural",
                rule_id="PRO-003",
                severity="medium",
                points=30,
                description="No decision recorded despite issued award",
                evidence={"has_decision": False, "has_award": True},
            )
        )

    return findings


# ===========================================================================
# Registry of all evaluators
# ===========================================================================


DIMENSION_EVALUATORS = {
    "ownership": evaluate_ownership,
    "litigation": evaluate_litigation,
    "encumbrance": evaluate_encumbrance,
    "mutation": evaluate_mutation,
    "compensation": evaluate_compensation,
    "payment": evaluate_payment,
    "document": evaluate_document,
    "geospatial": evaluate_geospatial,
    "procedural": evaluate_procedural,
}


def evaluate_dimension(
    dimension: str, facts: ParcelFacts, now: datetime
) -> list[RiskFinding]:
    """Evaluate a single dimension and return its findings."""
    if dimension == "ownership":
        return evaluate_ownership(facts)
    if dimension == "litigation":
        return evaluate_litigation(facts, now)
    if dimension == "encumbrance":
        return evaluate_encumbrance(facts)
    if dimension == "mutation":
        return evaluate_mutation(facts, now)
    if dimension == "compensation":
        return evaluate_compensation(facts)
    if dimension == "payment":
        return evaluate_payment(facts, now)
    if dimension == "document":
        return evaluate_document(facts)
    if dimension == "geospatial":
        return evaluate_geospatial(facts)
    if dimension == "procedural":
        return evaluate_procedural(facts, now)
    raise ValueError(f"Unknown risk dimension: {dimension}")
