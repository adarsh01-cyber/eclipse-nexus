"""Layer 4 — Risk engine unit tests.

Tests every rule (OWN-001 through PRO-003) with synthetic ParcelFacts,
plus edge cases (clamp, negative points, confidence, determinism,
Decimal safety, missing data, ownership share calculation, and
personal-data protection).

These tests do NOT require a database — they use the ``ParcelFacts``
container directly and call the evaluator functions from
``app.risk.rules`` and the ``RiskEngine._compute`` method.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.risk.config import RISK_DIMENSIONS, risk_level_from_score
from app.risk.engine import RiskEngine
from app.risk.rules import (
    ParcelFacts,
    evaluate_compensation,
    evaluate_document,
    evaluate_encumbrance,
    evaluate_geospatial,
    evaluate_litigation,
    evaluate_mutation,
    evaluate_ownership,
    evaluate_payment,
    evaluate_procedural,
)

# ---------------------------------------------------------------------------
# Helpers — build synthetic ParcelFacts
# ---------------------------------------------------------------------------


NOW = datetime(2024, 7, 1, 12, 0, 0, tzinfo=UTC)


def _mock_owner(
    name: str = "Test Owner",
    aadhaar: str | None = "0000-1111-2222",
    pan: str | None = "AAAA0000A",
) -> Any:
    o = MagicMock()
    o.name = name
    o.aadhaar_number = aadhaar
    o.pan_number = pan
    return o


def _mock_parcel_owner(share: float = 100.0, role: str = "primary") -> Any:
    po = MagicMock()
    po.share_percentage = Decimal(str(share))
    po.role = role
    return po


def _mock_mutation(
    mdate: date | None = None,
    mtype: str = "sale",
    from_owner: str = "A",
    to_owner: str = "B",
    document_ref: str | None = "DOC-001",
) -> Any:
    m = MagicMock()
    m.mutation_date = mdate or date(2024, 1, 1)
    m.mutation_type = mtype
    m.from_owner = from_owner
    m.to_owner = to_owner
    m.document_ref = document_ref
    return m


def _mock_encumbrance(
    etype: str = "mortgage",
    amount: float | None = 100_000.0,
    status: str = "active",
) -> Any:
    e = MagicMock()
    e.encumbrance_type = etype
    e.amount = Decimal(str(amount)) if amount is not None else None
    e.status = status
    return e


def _mock_litigation(
    case_number: str = "CIV-001",
    status: str = "pending",
    filed_date: date | None = None,
) -> Any:
    c = MagicMock()
    c.case_number = case_number
    c.status = status
    c.filed_date = filed_date or date(2024, 1, 1)
    return c


def _mock_award(
    amount: float = 500_000.0,
    status: str = "issued",
    award_date: date | None = None,
) -> Any:
    a = MagicMock()
    a.award_amount = Decimal(str(amount))
    a.status = status
    a.award_date = award_date or date(2024, 3, 1)
    return a


def _mock_payment(
    amount: float = 500_000.0,
    status: str = "completed",
    payment_date: date | None = None,
) -> Any:
    p = MagicMock()
    p.amount = Decimal(str(amount))
    p.status = status
    p.payment_date = payment_date or date(2024, 3, 15)
    return p


def _mock_document(
    dtype: str = "title_deed",
    file_ref: str = "s3://doc.pdf",
) -> Any:
    d = MagicMock()
    d.document_type = dtype
    d.file_ref = file_ref
    return d


def _mock_action(
    atype: str = "inspection",
    action_date: datetime | None = None,
) -> Any:
    a = MagicMock()
    a.action_type = atype
    a.action_date = action_date or datetime(2024, 6, 1, tzinfo=UTC)
    return a


def _mock_alert(
    alert_type: str = "satellite_change",
    acknowledged: bool = False,
) -> Any:
    al = MagicMock()
    al.alert_type = alert_type
    al.acknowledged = acknowledged
    return al


def _facts(**overrides: Any) -> ParcelFacts:
    """Build a minimal ParcelFacts with sensible defaults."""
    defaults: dict[str, Any] = {
        "parcel_id": 1,
        "parcel_internal_id": 1,
        "parcel_id_str": "PARC001",
        "project_id": 1,
        "owner_name": "Test Owner",
        "satellite_change_alert": False,
        "geometry_exists": True,
        "parcel_owners": [_mock_parcel_owner(100.0)],
        "owners": [_mock_owner()],
        "mutations": [],
        "encumbrances": [],
        "litigation_cases": [],
        "awards": [],
        "payments": [],
        "documents": [],
        "officer_actions": [],
        "alerts": [],
    }
    defaults.update(overrides)
    return ParcelFacts(**defaults)


# ===========================================================================
# OWN-001 through OWN-005
# ===========================================================================


class TestOwnershipRules:
    def test_own_001_more_than_3_owners(self):
        facts = _facts(
            parcel_owners=[_mock_parcel_owner() for _ in range(4)],
            owners=[_mock_owner() for _ in range(4)],
        )
        f = evaluate_ownership(facts)
        assert any(r.rule_id == "OWN-001" and r.points == 60 for r in f)

    def test_own_001_not_fired_with_3_or_fewer(self):
        facts = _facts(
            parcel_owners=[_mock_parcel_owner() for _ in range(3)],
        )
        f = evaluate_ownership(facts)
        assert not any(r.rule_id == "OWN-001" for r in f)

    def test_own_002_zero_owners(self):
        facts = _facts(parcel_owners=[], owners=[])
        f = evaluate_ownership(facts)
        assert any(r.rule_id == "OWN-002" and r.points == 80 for r in f)

    def test_own_003_shares_not_100(self):
        facts = _facts(
            parcel_owners=[
                _mock_parcel_owner(40.0),
                _mock_parcel_owner(40.0),
            ],
        )
        f = evaluate_ownership(facts)
        assert any(r.rule_id == "OWN-003" and r.points == 50 for r in f)

    def test_own_003_shares_exactly_100(self):
        facts = _facts(
            parcel_owners=[
                _mock_parcel_owner(50.0),
                _mock_parcel_owner(50.0),
            ],
        )
        f = evaluate_ownership(facts)
        assert not any(r.rule_id == "OWN-003" for r in f)

    def test_own_004_no_government_id(self):
        facts = _facts(
            owners=[_mock_owner(aadhaar=None, pan=None)],
        )
        f = evaluate_ownership(facts)
        finding = next(r for r in f if r.rule_id == "OWN-004")
        assert finding.points == 30
        # Evidence must NOT contain actual Aadhaar/PAN values
        for ev in finding.evidence.get("unverified_owners", []):
            assert "aadhaar_number" not in ev
            assert "pan_number" not in ev
            assert ev["aadhaar_present"] is False
            assert ev["pan_present"] is False

    def test_own_004_not_fired_with_aadhaar(self):
        facts = _facts(owners=[_mock_owner(aadhaar="0000-1111-2222")])
        f = evaluate_ownership(facts)
        assert not any(r.rule_id == "OWN-004" for r in f)

    def test_own_005_null_owner_name(self):
        facts = _facts(owner_name=None)
        f = evaluate_ownership(facts)
        assert any(r.rule_id == "OWN-005" and r.points == 25 for r in f)

    def test_own_005_not_fired_with_name(self):
        facts = _facts(owner_name="Test Owner")
        f = evaluate_ownership(facts)
        assert not any(r.rule_id == "OWN-005" for r in f)


# ===========================================================================
# LIT-001 through LIT-004
# ===========================================================================


class TestLitigationRules:
    def test_lit_001_two_or_more_pending(self):
        facts = _facts(
            litigation_cases=[
                _mock_litigation("CIV-001", "pending"),
                _mock_litigation("CIV-002", "pending"),
            ]
        )
        f = evaluate_litigation(facts, NOW)
        assert any(r.rule_id == "LIT-001" and r.points == 90 for r in f)

    def test_lit_002_one_pending(self):
        facts = _facts(litigation_cases=[_mock_litigation("CIV-001", "pending")])
        f = evaluate_litigation(facts, NOW)
        assert any(r.rule_id == "LIT-002" and r.points == 60 for r in f)

    def test_lit_003_disposed_reduces_risk(self):
        facts = _facts(litigation_cases=[_mock_litigation("CIV-001", "disposed")])
        f = evaluate_litigation(facts, NOW)
        assert any(r.rule_id == "LIT-003" and r.points == -10 for r in f)

    def test_lit_004_long_pending_case(self):
        old_date = date(2021, 1, 1)  # >2 years before NOW (2024-07-01)
        facts = _facts(
            litigation_cases=[
                _mock_litigation("CIV-001", "pending", filed_date=old_date),
            ]
        )
        f = evaluate_litigation(facts, NOW)
        assert any(r.rule_id == "LIT-004" and r.points == 20 for r in f)

    def test_lit_004_not_fired_recent_case(self):
        recent = date(2024, 6, 1)
        facts = _facts(
            litigation_cases=[
                _mock_litigation("CIV-001", "pending", filed_date=recent),
            ]
        )
        f = evaluate_litigation(facts, NOW)
        assert not any(r.rule_id == "LIT-004" for r in f)


# ===========================================================================
# ENC-001 through ENC-004
# ===========================================================================


class TestEncumbranceRules:
    def test_enc_001_two_or_more_active(self):
        facts = _facts(
            encumbrances=[
                _mock_encumbrance("mortgage"),
                _mock_encumbrance("lien"),
            ]
        )
        f = evaluate_encumbrance(facts)
        assert any(r.rule_id == "ENC-001" and r.points == 70 for r in f)

    def test_enc_002_one_active(self):
        facts = _facts(encumbrances=[_mock_encumbrance("mortgage")])
        f = evaluate_encumbrance(facts)
        assert any(r.rule_id == "ENC-002" and r.points == 40 for r in f)

    def test_enc_003_active_lien(self):
        facts = _facts(encumbrances=[_mock_encumbrance("lien")])
        f = evaluate_encumbrance(facts)
        assert any(r.rule_id == "ENC-003" and r.points == 20 for r in f)

    def test_enc_004_encumbrance_exceeds_award(self):
        facts = _facts(
            encumbrances=[_mock_encumbrance(amount=600_000.0)],
            awards=[_mock_award(amount=500_000.0)],
        )
        f = evaluate_encumbrance(facts)
        assert any(r.rule_id == "ENC-004" and r.points == 15 for r in f)

    def test_enc_004_not_fired_encumbrance_under_award(self):
        facts = _facts(
            encumbrances=[_mock_encumbrance(amount=100_000.0)],
            awards=[_mock_award(amount=500_000.0)],
        )
        f = evaluate_encumbrance(facts)
        assert not any(r.rule_id == "ENC-004" for r in f)


# ===========================================================================
# MUT-001 through MUT-004
# ===========================================================================


class TestMutationRules:
    def test_mut_001_four_or_more_mutations(self):
        facts = _facts(mutations=[_mock_mutation() for _ in range(4)])
        f = evaluate_mutation(facts, NOW)
        assert any(r.rule_id == "MUT-001" and r.points == 60 for r in f)

    def test_mut_002_recent_mutation(self):
        recent = date(2024, 6, 1)  # within 365 days of NOW
        facts = _facts(mutations=[_mock_mutation(mdate=recent)])
        f = evaluate_mutation(facts, NOW)
        assert any(r.rule_id == "MUT-002" and r.points == 35 for r in f)

    def test_mut_003_unverified_mutation(self):
        facts = _facts(mutations=[_mock_mutation(document_ref=None)])
        f = evaluate_mutation(facts, NOW)
        assert any(r.rule_id == "MUT-003" and r.points == 30 for r in f)

    def test_mut_004_chain_gap(self):
        facts = _facts(
            mutations=[
                _mock_mutation(from_owner="A", to_owner="B"),
                _mock_mutation(from_owner="C", to_owner="D"),  # gap: expected B, got C
            ]
        )
        f = evaluate_mutation(facts, NOW)
        assert any(r.rule_id == "MUT-004" and r.points == 45 for r in f)

    def test_mut_004_no_gap(self):
        facts = _facts(
            mutations=[
                _mock_mutation(from_owner="A", to_owner="B"),
                _mock_mutation(from_owner="B", to_owner="C"),  # chain: B matches
            ]
        )
        f = evaluate_mutation(facts, NOW)
        assert not any(r.rule_id == "MUT-004" for r in f)


# ===========================================================================
# CMP-001 through CMP-003
# ===========================================================================


class TestCompensationRules:
    def test_cmp_001_no_award_with_project(self):
        facts = _facts(awards=[], project_id=1)
        f = evaluate_compensation(facts)
        assert any(r.rule_id == "CMP-001" and r.points == 40 for r in f)

    def test_cmp_002_null_award_amount(self):
        facts = _facts(awards=[_mock_award(amount=0)])
        f = evaluate_compensation(facts)
        assert any(r.rule_id == "CMP-002" and r.points == 50 for r in f)

    def test_cmp_003_contested_award(self):
        facts = _facts(awards=[_mock_award(status="contested")])
        f = evaluate_compensation(facts)
        assert any(r.rule_id == "CMP-003" and r.points == 60 for r in f)


# ===========================================================================
# PAY-001 through PAY-004
# ===========================================================================


class TestPaymentRules:
    def test_pay_001_no_payments_on_issued_award(self):
        facts = _facts(
            awards=[_mock_award(status="issued")],
            payments=[],
        )
        f = evaluate_payment(facts, NOW)
        assert any(r.rule_id == "PAY-001" and r.points == 70 for r in f)

    def test_pay_002_partial_payment(self):
        facts = _facts(
            awards=[_mock_award(amount=500_000.0)],
            payments=[_mock_payment(amount=200_000.0)],
        )
        f = evaluate_payment(facts, NOW)
        assert any(r.rule_id == "PAY-002" and r.points == 45 for r in f)

    def test_pay_003_pending_payment(self):
        facts = _facts(
            awards=[_mock_award()],
            payments=[_mock_payment(status="pending")],
        )
        f = evaluate_payment(facts, NOW)
        assert any(r.rule_id == "PAY-003" and r.points == 35 for r in f)

    def test_pay_004_payment_delay_over_180_days(self):
        old_award_date = date(2023, 1, 1)  # >180 days before NOW
        facts = _facts(
            awards=[_mock_award(award_date=old_award_date)],
            payments=[_mock_payment(amount=100_000.0)],
        )
        f = evaluate_payment(facts, NOW)
        assert any(r.rule_id == "PAY-004" and r.points == 20 for r in f)

    def test_pay_division_by_zero_safe(self):
        """Award amount = 0 must not cause division by zero in PAY-002."""
        facts = _facts(
            awards=[_mock_award(amount=0)],
            payments=[_mock_payment(amount=100_000.0)],
        )
        # Should not raise
        f = evaluate_payment(facts, NOW)
        # PAY-002 should NOT fire because award_amount is 0 (not >0)
        assert not any(r.rule_id == "PAY-002" for r in f)


# ===========================================================================
# DOC-001 through DOC-003
# ===========================================================================


class TestDocumentRules:
    def test_doc_001_no_documents(self):
        facts = _facts(documents=[])
        f = evaluate_document(facts)
        assert any(r.rule_id == "DOC-001" and r.points == 60 for r in f)

    def test_doc_002_no_title_deed(self):
        facts = _facts(documents=[_mock_document(dtype="notice")])
        f = evaluate_document(facts)
        assert any(r.rule_id == "DOC-002" and r.points == 35 for r in f)

    def test_doc_003_missing_file_ref(self):
        facts = _facts(documents=[_mock_document(file_ref="")])
        f = evaluate_document(facts)
        assert any(r.rule_id == "DOC-003" and r.points == 15 for r in f)


# ===========================================================================
# GEO-001 through GEO-003
# ===========================================================================


class TestGeospatialRules:
    def test_geo_001_satellite_change(self):
        facts = _facts(satellite_change_alert=True)
        f = evaluate_geospatial(facts)
        assert any(r.rule_id == "GEO-001" and r.points == 60 for r in f)

    def test_geo_002_no_geometry(self):
        facts = _facts(geometry_exists=False)
        f = evaluate_geospatial(facts)
        assert any(r.rule_id == "GEO-002" and r.points == 40 for r in f)

    def test_geo_003_unack_spatial_alerts(self):
        facts = _facts(alerts=[_mock_alert("boundary_dispute", acknowledged=False)])
        f = evaluate_geospatial(facts)
        assert any(r.rule_id == "GEO-003" and r.points == 35 for r in f)


# ===========================================================================
# PRO-001 through PRO-003
# ===========================================================================


class TestProceduralRules:
    def test_pro_001_no_actions_with_award(self):
        facts = _facts(officer_actions=[], awards=[_mock_award()])
        f = evaluate_procedural(facts, NOW)
        assert any(r.rule_id == "PRO-001" and r.points == 40 for r in f)

    def test_pro_002_stale_action(self):
        old_date = datetime(2024, 1, 1, tzinfo=UTC)  # >90 days before NOW
        facts = _facts(officer_actions=[_mock_action(action_date=old_date)])
        f = evaluate_procedural(facts, NOW)
        assert any(r.rule_id == "PRO-002" and r.points == 35 for r in f)

    def test_pro_003_no_decision_with_award(self):
        facts = _facts(
            officer_actions=[_mock_action(atype="inspection")],
            awards=[_mock_award()],
        )
        f = evaluate_procedural(facts, NOW)
        assert any(r.rule_id == "PRO-003" and r.points == 30 for r in f)


# ===========================================================================
# Engine-level tests: scoring, clamping, confidence, determinism
# ===========================================================================


class TestEngineScoring:
    def _engine(self):
        return RiskEngine.__new__(RiskEngine)  # bypass __init__ (no DB needed)

    def test_dimension_score_clamp(self):
        """Sum of points > 100 → clamped to 100.

        LIT-001 fires (90) + LIT-004 fires (20) = 110 → clamped to 100.
        LIT-004 requires the case to be >730 days old, so we use a 2021 date.
        """
        old_date = date(2021, 1, 1)  # >730 days before NOW (2024-07-01)
        facts = _facts(
            litigation_cases=[
                _mock_litigation("C1", "pending", filed_date=old_date),
                _mock_litigation("C2", "pending", filed_date=old_date),
            ],
        )
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.dimensions["litigation"].score == 100

    def test_negative_points_never_below_zero(self):
        """Disposed case gives -10; no other findings → score = 0 (not -10)."""
        facts = _facts(litigation_cases=[_mock_litigation("C1", "disposed")])
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.dimensions["litigation"].score == 0

    def test_weighted_overall_score(self):
        """Verify overall_score is the weighted sum of dimension scores.

        A fully CLEAN parcel (all data present, no issues) should
        produce overall_score = 0.
        """
        engine = self._engine()
        # Provide a fully clean parcel: award exists, fully paid, docs, actions
        facts = _facts(
            awards=[_mock_award(amount=500_000.0)],
            payments=[_mock_payment(amount=500_000.0)],
            documents=[_mock_document(dtype="title_deed")],
            officer_actions=[_mock_action(atype="decision")],
        )
        snapshot = engine._compute(facts, NOW)
        assert snapshot.overall_score == 0
        assert snapshot.risk_level == "low"

    def test_overall_score_with_findings(self):
        """A parcel with litigation findings should have a non-zero score.

        LIT-001 fires for 2 pending cases → 90 points. Litigation
        weight = 0.20 → contribution = 90 × 0.20 = 18.0.
        """
        facts = _facts(
            litigation_cases=[
                _mock_litigation("C1", "pending"),
                _mock_litigation("C2", "pending"),
            ]
        )
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.overall_score > 0
        # Litigation weight is 0.20, score is 90 → contribution = 18.0
        assert snapshot.dimensions["litigation"].contribution == 18.0

    def test_risk_level_thresholds(self):
        assert risk_level_from_score(0) == "low"
        assert risk_level_from_score(29) == "low"
        assert risk_level_from_score(30) == "medium"
        assert risk_level_from_score(59) == "medium"
        assert risk_level_from_score(60) == "high"
        assert risk_level_from_score(84) == "high"
        assert risk_level_from_score(85) == "critical"
        assert risk_level_from_score(100) == "critical"

    def test_confidence_between_0_and_1(self):
        engine = self._engine()
        snapshot = engine._compute(_facts(), NOW)
        assert 0.0 <= snapshot.confidence <= 1.0

    def test_missing_data_reduces_confidence(self):
        """A parcel with missing government IDs should have confidence < 1."""
        facts = _facts(owners=[_mock_owner(aadhaar=None, pan=None)])
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        # OWN-004 fires with missing_data, reducing ownership confidence
        assert snapshot.dimensions["ownership"].confidence < 1.0

    def test_deterministic_output(self):
        """Same inputs → same output."""
        engine = self._engine()
        facts = _facts(litigation_cases=[_mock_litigation("C1", "pending")])
        s1 = engine._compute(facts, NOW)
        s2 = engine._compute(facts, NOW)
        assert s1.overall_score == s2.overall_score
        assert s1.risk_level == s2.risk_level
        assert s1.confidence == s2.confidence

    def test_decimal_monetary_comparison(self):
        """PAY-002 must handle Decimal amounts correctly."""
        facts = _facts(
            awards=[_mock_award(amount=Decimal("500000.00"))],
            payments=[_mock_payment(amount=Decimal("250000.00"))],
        )
        f = evaluate_payment(facts, NOW)
        finding = next((r for r in f if r.rule_id == "PAY-002"), None)
        assert finding is not None
        assert finding.evidence["payment_ratio"] == 0.5

    def test_weights_sum_to_one(self):
        total = sum(d["weight"] for d in RISK_DIMENSIONS.values())
        assert abs(total - 1.0) < 1e-9

    def test_personal_data_never_exposed(self):
        """Evidence must never contain actual Aadhaar/PAN values."""
        facts = _facts(
            owners=[_mock_owner(aadhaar="1234-5678-9012", pan="ABCDE1234F")],
        )
        f = evaluate_ownership(facts)
        for finding in f:
            evidence_str = str(finding.evidence)
            assert "1234-5678-9012" not in evidence_str
            assert "ABCDE1234F" not in evidence_str


# ===========================================================================
# Scenario tests
# ===========================================================================


class TestScenarios:
    def _engine(self):
        return RiskEngine.__new__(RiskEngine)

    def test_clean_parcel_low_risk(self):
        """A CLEAN parcel (single owner, no issues) should have low risk."""
        facts = _facts(
            parcel_owners=[_mock_parcel_owner(100.0)],
            owners=[_mock_owner(aadhaar="0000-1111-2222", pan="AAAA0000A")],
            owner_name="Test Owner",
            mutations=[],
            encumbrances=[],
            litigation_cases=[],
            awards=[_mock_award(amount=500_000.0)],
            payments=[_mock_payment(amount=500_000.0)],
            documents=[_mock_document(dtype="title_deed")],
            officer_actions=[_mock_action(atype="decision")],
        )
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.overall_score <= 29
        assert snapshot.risk_level == "low"

    def test_mixed_risk_parcel_high_risk(self):
        """A MIXED_RISK parcel (multiple issues) should have high risk."""
        facts = _facts(
            parcel_owners=[
                _mock_parcel_owner(50.0),
                _mock_parcel_owner(60.0),
            ],  # sum=110
            owners=[
                _mock_owner(name="Owner A", aadhaar=None, pan=None),
                _mock_owner(name="Owner B", aadhaar=None, pan=None),
            ],
            litigation_cases=[
                _mock_litigation("CIV-001", "pending"),
                _mock_litigation("CIV-002", "pending"),
            ],
            encumbrances=[
                _mock_encumbrance("mortgage", 300_000.0),
                _mock_encumbrance("lien", 50_000.0),
            ],
            mutations=[
                _mock_mutation(mdate=date(2024, 5, 1), document_ref=None),
                _mock_mutation(from_owner="A", to_owner="B"),
                _mock_mutation(from_owner="C", to_owner="D"),  # chain gap
            ],
            awards=[_mock_award(amount=500_000.0)],
            payments=[],  # no payments
            documents=[],  # no documents
            officer_actions=[],  # no actions
            satellite_change_alert=True,
        )
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.overall_score >= 60
        assert snapshot.risk_level in ("high", "critical")

    def test_mutation_risk_scenario(self):
        """A MUTATION_RISK parcel should have elevated mutation score."""
        facts = _facts(
            parcel_owners=[
                _mock_parcel_owner(33.33),
                _mock_parcel_owner(33.33),
                _mock_parcel_owner(33.34),
            ],
            mutations=[
                _mock_mutation(mdate=date(2024, 5, 1)),
                _mock_mutation(mdate=date(2024, 3, 1)),
                _mock_mutation(mdate=date(2024, 1, 1)),
                _mock_mutation(mdate=date(2023, 11, 1), document_ref=None),
            ],
        )
        engine = self._engine()
        snapshot = engine._compute(facts, NOW)
        assert snapshot.dimensions["mutation"].score > 0
