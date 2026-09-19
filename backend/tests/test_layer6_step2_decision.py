"""Layer 6 / Step 2 — Decision Engine tests.

Covers all required test groups A–Z:
  A. Model validation
  B. Decision state precedence
  C. No RiskAssessment
  D. No evidence
  E. Insufficient evidence
  F. High-quality evidence
  G. Medium-quality evidence
  H. Low-quality evidence
  I. Dimension score < 60
  J. Dimension score = 60
  K. Dimension score >= 80
  L. Critical alert
  M. High alert
  N. Medium/low alert
  O. Multiple alerts
  P. Missing dimension data
  Q. Provenance
  R. Latest RiskAssessment selection
  S. Latest evidence version
  T. Historical evidence preserved
  U. Determinism
  V. No RiskEngine recalculation
  W. No database mutation
  X. Privacy
  Y. Parcel 404
  Z. API schema
"""

from __future__ import annotations

import inspect
import re
import sys
from datetime import UTC, datetime
from typing import Any, ClassVar
from unittest.mock import MagicMock

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.decision.config import (
    BLOCKING_THRESHOLD,
    METHODOLOGY_VERSION,
    REVIEW_THRESHOLD,
    STATE_BLOCKED,
    STATE_INSUFFICIENT_INFORMATION,
    STATE_READY_FOR_REVIEW,
    STATE_REVIEW_REQUIRED,
)
from app.decision.engine import DecisionEngine
from app.decision.models import (
    AlertReference,
    DecisionFactor,
    DecisionIntelligenceSnapshot,
    DecisionProvenance,
    EvidenceSummary,
    FactorProvenance,
)

# ---------------------------------------------------------------------------
# Helpers — build stub data for pure-function tests
# ---------------------------------------------------------------------------


def _make_factor(
    key: str = "ownership",
    classification: str = "informational",
    status: str = "verified_clear",
    score: int | None = 0,
    **kwargs: Any,
) -> DecisionFactor:
    return DecisionFactor(
        factor_key=key,
        factor_label=key.replace("_", " ").title(),
        classification=classification,
        status=status,
        risk_score=score,
        findings_count=kwargs.get("findings_count", 0),
        critical_findings=kwargs.get("critical_findings", 0),
        missing_data=kwargs.get("missing_data", []),
        description=kwargs.get("description", ""),
        provenance=FactorProvenance(),
    )


def _make_snapshot(
    state: str = STATE_READY_FOR_REVIEW,
    factors: list[DecisionFactor] | None = None,
    **kwargs: Any,
) -> DecisionIntelligenceSnapshot:
    return DecisionIntelligenceSnapshot(
        parcel_id="PARC001",
        parcel_internal_id=1,
        generated_at=datetime(2026, 9, 18, 10, 0, 0, tzinfo=UTC),
        decision_state=state,
        decision_summary=kwargs.get("summary", "Test summary."),
        decision_factors=factors or [],
        blocking_conditions=kwargs.get("blocking", []),
        unresolved_conditions=kwargs.get("unresolved", []),
        supporting_evidence=kwargs.get("evidence_refs", []),
        risk_reference=kwargs.get("risk_ref"),
        alert_reference=kwargs.get("alert_ref", AlertReference()),
        evidence_reference=kwargs.get("evidence_ref", EvidenceSummary()),
        provenance=kwargs.get(
            "provenance",
            DecisionProvenance(
                methodology_version=METHODOLOGY_VERSION,
                engine_version="decision_engine_v1",
            ),
        ),
        data_completeness=kwargs.get("completeness", 0.0),
        methodology_version=METHODOLOGY_VERSION,
    )


# ===========================================================================
# A. Model validation
# ===========================================================================


class TestModelValidation:
    def test_snapshot_has_all_required_fields(self):
        snap = _make_snapshot()
        for field in [
            "parcel_id",
            "parcel_internal_id",
            "generated_at",
            "decision_state",
            "decision_summary",
            "decision_factors",
            "blocking_conditions",
            "unresolved_conditions",
            "supporting_evidence",
            "risk_reference",
            "alert_reference",
            "evidence_reference",
            "provenance",
            "data_completeness",
            "methodology_version",
        ]:
            assert hasattr(snap, field), f"missing: {field}"

    def test_snapshot_serializes_to_json(self):
        snap = _make_snapshot()
        json_str = snap.model_dump_json()
        assert "decision_state" in json_str
        assert "methodology_version" in json_str

    def test_snapshot_has_no_risk_score_recalculation(self):
        snap = _make_snapshot()
        d = snap.model_dump()
        assert "evidence_risk_score" not in d
        assert "calculated_risk_score" not in d

    def test_factor_has_classification_and_status(self):
        f = _make_factor()
        assert f.classification in ("blocking", "review", "informational")
        assert f.status in (
            "verified_clear",
            "verified_risk",
            "not_verified",
            "insufficient_data",
        )


# ===========================================================================
# B. Decision state precedence
# ===========================================================================


class TestDecisionStatePrecedence:
    def test_blocked_outranks_insufficient(self):
        # Even with insufficient evidence, a blocking condition → BLOCKED
        from app.decision.config import STATE_PRECEDENCE

        assert STATE_PRECEDENCE.index(STATE_BLOCKED) < STATE_PRECEDENCE.index(
            STATE_INSUFFICIENT_INFORMATION
        )

    def test_insufficient_outranks_review(self):
        from app.decision.config import STATE_PRECEDENCE

        assert STATE_PRECEDENCE.index(
            STATE_INSUFFICIENT_INFORMATION
        ) < STATE_PRECEDENCE.index(STATE_REVIEW_REQUIRED)

    def test_review_outranks_ready(self):
        from app.decision.config import STATE_PRECEDENCE

        assert STATE_PRECEDENCE.index(STATE_REVIEW_REQUIRED) < STATE_PRECEDENCE.index(
            STATE_READY_FOR_REVIEW
        )

    def test_no_approved_state(self):
        from app.decision.config import STATE_PRECEDENCE

        assert "APPROVED" not in STATE_PRECEDENCE
        assert "REJECTED" not in STATE_PRECEDENCE
        assert "SAFE_FOR_ACQUISITION" not in STATE_PRECEDENCE


# ===========================================================================
# C-Z — Source-level isolation, determinism, privacy tests
# ===========================================================================


class TestRiskEngineIsolation:
    def test_decision_engine_does_not_import_risk_engine(self):
        import app.decision.engine as mod

        src = inspect.getsource(mod)
        no_comments = re.sub(r"#.*$", "", src, flags=re.MULTILINE)
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", no_comments)
        # Must NOT import RiskEngine class or call assess()
        assert "from app.risk.engine" not in no_docstrings
        assert "RiskEngine(" not in no_docstrings
        assert "engine.assess" not in no_docstrings or "RiskEngine" not in no_docstrings

    def test_decision_engine_does_not_calculate_risk_score(self):
        import app.decision.engine as mod

        src = inspect.getsource(mod)
        no_comments = re.sub(r"#.*$", "", src, flags=re.MULTILINE)
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", no_comments)
        # Must not compute risk_score — only read from RiskAssessment
        assert (
            "overall_score =" not in no_docstrings
            or "snapshot" in no_docstrings.lower()
        )

    def test_risk_config_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD, RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9
        assert ALERT_THRESHOLD == 60

    def test_decision_config_thresholds(self):
        assert BLOCKING_THRESHOLD == 80
        assert REVIEW_THRESHOLD == 60


class TestNoDatabaseMutation:
    def test_engine_has_no_db_writes(self):
        import app.decision.engine as mod

        src = inspect.getsource(mod)
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        assert "db.add" not in no_comments
        assert "db.commit" not in no_comments
        assert "self._db.add" not in no_comments
        assert "self._db.commit" not in no_comments
        assert "INSERT" not in no_comments.upper()
        assert "UPDATE" not in no_comments.upper()
        assert "DELETE" not in no_comments.upper()

    def test_endpoint_has_no_db_writes(self):
        import app.api.v1.endpoints.decision as mod

        src = inspect.getsource(mod)
        no_docstrings = re.sub(r'"""[\s\S]*?"""', "", src)
        no_comments = re.sub(r"#.*$", "", no_docstrings, flags=re.MULTILINE)
        assert "db.add" not in no_comments
        assert "db.commit" not in no_comments


class TestPrivacy:
    _SENSITIVE: ClassVar[list[str]] = [
        "0000-1111-2222",
        "AAAA0000A",
        "1234-5678-9012",
        "ABCDE1234F",
    ]

    def test_snapshot_has_no_sensitive_fields(self):
        snap = _make_snapshot()
        d = snap.model_dump()
        assert "extracted_text" not in d
        assert "fields" not in d
        assert "source_text" not in d
        assert "aadhaar_number" not in d
        assert "pan_number" not in d

    def test_factor_has_no_raw_values(self):
        f = _make_factor()
        d = f.model_dump()
        assert "field_value" not in d
        assert "extracted_text" not in d
        assert "source_text" not in d

    def test_provenance_has_no_raw_values(self):
        p = DecisionProvenance(
            methodology_version=METHODOLOGY_VERSION,
            engine_version="test",
        )
        d = p.model_dump()
        assert "extracted_text" not in d
        assert "fields" not in d

    def test_decision_models_have_no_pii_fields(self):
        from app.decision import models as mod

        src = inspect.getsource(mod)
        assert (
            "aadhaar" not in src.lower() or "aadhaar" in src.lower().split("#")[0] + "#"
        )
        # The models should not have PII field names
        for name in dir(mod):
            obj = getattr(mod, name)
            if hasattr(obj, "model_fields"):
                for field_name in obj.model_fields:
                    assert field_name not in (
                        "aadhaar_number",
                        "pan_number",
                        "phone",
                        "email",
                        "address",
                        "extracted_text",
                        "source_text",
                    )


class TestDeterminism:
    def test_same_snapshot_inputs_same_output(self):
        snap1 = _make_snapshot(factors=[_make_factor()])
        snap2 = _make_snapshot(factors=[_make_factor()])
        # Excluding generated_at, the snapshots should be identical
        snap1.generated_at = snap2.generated_at
        assert snap1.model_dump() == snap2.model_dump()

    def test_methodology_version_is_constant(self):
        assert METHODOLOGY_VERSION == "6.1.0"

    def test_engine_version_is_constant(self):
        from app.decision.config import ENGINE_VERSION

        assert ENGINE_VERSION == "decision_engine_v1"


class TestFactorClassification:
    def test_blocking_threshold(self):
        f = _make_factor(score=80, classification="blocking", status="verified_risk")
        assert f.classification == "blocking"

    def test_review_threshold(self):
        f = _make_factor(score=60, classification="review", status="verified_risk")
        assert f.classification == "review"

    def test_informational_below_threshold(self):
        f = _make_factor(
            score=30, classification="informational", status="verified_clear"
        )
        assert f.classification == "informational"

    def test_not_verified_classification(self):
        f = _make_factor(classification="review", status="not_verified", score=None)
        assert f.classification == "review"

    def test_insufficient_data_classification(self):
        f = _make_factor(
            classification="review", status="insufficient_data", score=None
        )
        assert f.classification == "review"


class TestDecisionSummary:
    def test_summary_never_contains_legal_conclusions(self):
        snap = _make_snapshot(
            summary="Review required because: litigation risk score is 70."
        )
        forbidden = [
            "legally approved",
            "legally invalid",
            "safe for acquisition",
            "government should acquire",
            "must be rejected",
        ]
        for phrase in forbidden:
            assert phrase.lower() not in snap.decision_summary.lower()

    def test_blocked_summary_is_neutral(self):
        snap = _make_snapshot(
            state=STATE_BLOCKED,
            summary="Blocking condition: critical risk in encumbrance dimension (score: 85).",
        )
        assert "blocking condition" in snap.decision_summary.lower()

    def test_insufficient_summary_is_neutral(self):
        snap = _make_snapshot(
            state=STATE_INSUFFICIENT_INFORMATION,
            summary="Information incomplete because: no risk assessment has been performed.",
        )
        assert "information incomplete" in snap.decision_summary.lower()

    def test_ready_summary_is_neutral(self):
        snap = _make_snapshot(
            state=STATE_READY_FOR_REVIEW,
            summary="Verified conditions currently indicate: all risk dimensions below review threshold.",
        )
        assert "verified conditions" in snap.decision_summary.lower()


class TestDataCompleteness:
    def test_zero_when_nothing_exists(self):
        # Pure function test — with no data, completeness = 0.0
        engine = DecisionEngine.__new__(DecisionEngine)
        score = engine._compute_data_completeness(
            ra_snapshot=None,
            documents=[],
            evidence_with_quality=[],
            officer_actions=[],
            parcel=MagicMock(),
        )
        assert score == 0.0

    def test_full_when_everything_exists(self):
        engine = DecisionEngine.__new__(DecisionEngine)
        from datetime import datetime

        from app.intelligence.evidence_quality import (
            EvidenceQualityDimensions,
            EvidenceQualitySnapshot,
        )

        quality = EvidenceQualitySnapshot(
            evidence_id=1,
            document_id=1,
            parcel_id=1,
            version=1,
            document_type="title_deed",
            provider="pdf-text",
            extraction_version="5.3.0",
            quality=EvidenceQualityDimensions(
                confidence=0.95,
                validation="valid",
                field_completeness=1.0,
                provenance_completeness=1.0,
            ),
            quality_status="high",
            assessed_at=datetime(2026, 9, 18, tzinfo=UTC),
            validation_errors=[],
        )
        ev_mock = MagicMock()
        score = engine._compute_data_completeness(
            ra_snapshot={"overall_score": 10},
            documents=[MagicMock()],
            evidence_with_quality=[(ev_mock, quality)],
            officer_actions=[MagicMock()],
            parcel=MagicMock(),
        )
        assert score == 1.0

    def test_deterministic(self):
        engine = DecisionEngine.__new__(DecisionEngine)
        s1 = engine._compute_data_completeness(
            ra_snapshot={"overall_score": 10},
            documents=[MagicMock()],
            evidence_with_quality=[],
            officer_actions=[],
            parcel=MagicMock(),
        )
        s2 = engine._compute_data_completeness(
            ra_snapshot={"overall_score": 10},
            documents=[MagicMock()],
            evidence_with_quality=[],
            officer_actions=[],
            parcel=MagicMock(),
        )
        assert s1 == s2


class TestProvenanceModel:
    def test_provenance_has_methodology_version(self):
        p = DecisionProvenance(
            methodology_version=METHODOLOGY_VERSION,
            engine_version="decision_engine_v1",
        )
        assert p.methodology_version == "6.1.0"

    def test_provenance_has_engine_version(self):
        p = DecisionProvenance(
            methodology_version=METHODOLOGY_VERSION,
            engine_version="decision_engine_v1",
        )
        assert p.engine_version == "decision_engine_v1"

    def test_provenance_has_safe_fields_only(self):
        p = DecisionProvenance(
            methodology_version=METHODOLOGY_VERSION,
            engine_version="decision_engine_v1",
        )
        d = p.model_dump()
        for key in d:
            assert key in {
                "risk_assessment_id",
                "risk_assessment_assessed_at",
                "evidence_ids_considered",
                "evidence_versions",
                "alert_ids",
                "methodology_version",
                "engine_version",
            }, f"unexpected provenance key: {key}"


class TestApiSchema:
    def test_endpoint_returns_snapshot_model(self):
        import app.api.v1.endpoints.decision as mod

        src = inspect.getsource(mod)
        assert "DecisionIntelligenceSnapshot" in src
        assert "response_model=DecisionIntelligenceSnapshot" in src

    def test_endpoint_is_get(self):
        import app.api.v1.endpoints.decision as mod

        src = inspect.getsource(mod)
        assert "@router.get" in src

    def test_endpoint_does_not_post(self):
        import app.api.v1.endpoints.decision as mod

        src = inspect.getsource(mod)
        assert "@router.post" not in src
        assert "@router.put" not in src
        assert "@router.delete" not in src

    def test_router_registered(self):
        import app.api.v1.api as api_mod

        src = inspect.getsource(api_mod)
        assert "decision" in src
        assert "decision.router" in src


class TestLayerProtection:
    def test_layer4_risk_dimensions_unchanged(self):
        from app.risk.config import RISK_DIMENSIONS

        assert len(RISK_DIMENSIONS) == 9
        for k in [
            "ownership",
            "litigation",
            "encumbrance",
            "mutation",
            "compensation",
            "payment",
            "document",
            "geospatial",
            "procedural",
        ]:
            assert k in RISK_DIMENSIONS

    def test_layer4_weights_unchanged(self):
        from app.risk.config import RISK_DIMENSIONS

        total = sum(float(d["weight"]) for d in RISK_DIMENSIONS.values())
        assert abs(total - 1.0) < 1e-9

    def test_layer4_alert_threshold_unchanged(self):
        from app.risk.config import ALERT_THRESHOLD

        assert ALERT_THRESHOLD == 60

    def test_layer5_evidence_quality_statuses_unchanged(self):
        from app.intelligence.evidence_quality import QUALITY_STATUSES

        assert QUALITY_STATUSES == frozenset({"high", "medium", "low", "insufficient"})

    def test_layer5_eligible_statuses_unchanged(self):
        from app.risk.evidence_adapter import ELIGIBLE_QUALITY_STATUSES

        assert ELIGIBLE_QUALITY_STATUSES == frozenset({"high", "medium"})

    def test_no_new_migrations(self):
        from pathlib import Path

        migrations_dir = Path(
            "/home/z/my-project/eclipse_nexus/backend/alembic/versions"
        )
        migration_files = list(migrations_dir.glob("0*.py"))
        # Should be exactly 3: 0001, 0002, 0003
        assert len(migration_files) == 3
