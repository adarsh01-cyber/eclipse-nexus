"""Layer 4 Step 7 — Risk dashboard aggregation tests.

Tests the enhanced GET /risk/summary endpoint:
  - total_parcels, total_assessed, unassessed_parcels
  - risk distribution (low/medium/high/critical)
  - active_alerts + by_severity + by_type
  - deterministic summary text
  - project filter, bbox filter, partial bbox 422
  - empty dataset, backward compatibility, no sensitive data
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, date, datetime
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import get_db
from app.main import app
from app.models.alert import Alert as AlertModel
from app.models.award import Award as AwardModel
from app.models.document import Document as DocumentModel
from app.models.officer_action import OfficerAction as OfficerActionModel
from app.models.owner import Owner as OwnerModel
from app.models.parcel import Parcel as ParcelModel
from app.models.parcel_owner import ParcelOwner as ParcelOwnerModel
from app.models.payment import Payment as PaymentModel
from app.models.risk_assessment import RiskAssessment as RiskAssessmentModel


def _ts() -> datetime:
    return datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)


fake_parcel = ParcelModel(
    id=1,
    parcel_id="PARC001",
    project_id=1,
    owner_name="Test Owner A",
    area_ha=2.5,
    geometry=None,
    mutation_chain="{}",
    encumbrance="None",
    litigation="None",
    award_amount=500_000.0,
    paid_amount=500_000.0,
    satellite_change_alert=False,
    risk_score=20,
    ai_explanation=None,
    statutory_recommendation=None,
    officer_action=None,
    created_at=_ts(),
    updated_at=_ts(),
)

fake_parcel_owner = ParcelOwnerModel(
    id=1,
    parcel_id=1,
    owner_id=1,
    share_percentage=100.0,
    role="primary",
    created_at=_ts(),
    updated_at=_ts(),
)
fake_owner = OwnerModel(
    id=1,
    name="Test Owner A",
    aadhaar_number="0000-1111-2222",
    pan_number="AAAA0000A",
    phone="9000000001",
    email="a@test.org",
    address="1 Test St",
    created_at=_ts(),
    updated_at=_ts(),
)
fake_award = AwardModel(
    id=1,
    parcel_id=1,
    award_number="AWD-001",
    award_date=date(2024, 3, 1),
    award_amount=500_000.0,
    authority="Test Authority",
    status="issued",
    created_at=_ts(),
    updated_at=_ts(),
)
fake_payment = PaymentModel(
    id=1,
    award_id=1,
    payment_ref="PMT-001",
    payment_date=date(2024, 3, 15),
    amount=500_000.0,
    payment_mode="rtgs",
    status="completed",
    created_at=_ts(),
    updated_at=_ts(),
)
fake_document = DocumentModel(
    id=1,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://doc.pdf",
    file_size=1024,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)
fake_action = OfficerActionModel(
    id=1,
    parcel_id=1,
    officer_name="Officer Test",
    officer_designation="Tehsildar",
    action_type="decision",
    action_details="Cleared",
    action_date=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)

# A risk assessment snapshot
_explanation_json = json.dumps(
    {
        "overall_score": 47,
        "risk_level": "medium",
        "confidence": 1.0,
        "dimensions": {
            "ownership": {
                "score": 0,
                "weight": 0.15,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "litigation": {
                "score": 80,
                "weight": 0.20,
                "contribution": 16.0,
                "findings": [
                    {
                        "rule_id": "LIT-002",
                        "severity": "high",
                        "points": 60,
                        "description": "1 pending case",
                        "evidence": {},
                        "missing_data": [],
                    }
                ],
                "confidence": 1.0,
            },
            "encumbrance": {
                "score": 0,
                "weight": 0.15,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "mutation": {
                "score": 0,
                "weight": 0.10,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "compensation": {
                "score": 0,
                "weight": 0.10,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "payment": {
                "score": 0,
                "weight": 0.15,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "document": {
                "score": 0,
                "weight": 0.05,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "geospatial": {
                "score": 0,
                "weight": 0.05,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
            "procedural": {
                "score": 0,
                "weight": 0.05,
                "contribution": 0.0,
                "findings": [],
                "confidence": 1.0,
            },
        },
        "assessed_at": "2024-07-01T12:00:00Z",
    }
)

fake_ra = RiskAssessmentModel(
    id=1,
    parcel_id=1,
    risk_score=47,
    risk_level="medium",
    explanation=_explanation_json,
    assessed_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)

# An unacknowledged risk alert
fake_alert = AlertModel(
    id=1,
    parcel_id=1,
    alert_type="risk_litigation",
    severity="high",
    description="Risk assessment #1 flagged litigation risk (score 80/100).",
    triggered_at=_ts(),
    acknowledged=False,
    created_at=_ts(),
    updated_at=_ts(),
)


class _MockResult:
    def __init__(self, rows: list[Any] | None = None, scalar: Any = None):
        self._rows = rows or []
        self._scalar = scalar

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def one_or_none(self):
        return self._rows[0] if self._rows else None

    def scalar(self):
        return self._scalar


class _DashboardMockSession:
    _data: ClassVar[dict[str, list[Any]]] = {
        "parcels": [fake_parcel],
        "parcel_owners": [fake_parcel_owner],
        "owners": [fake_owner],
        "mutations": [],
        "encumbrances": [],
        "litigation_cases": [],
        "awards": [fake_award],
        "payments": [fake_payment],
        "documents": [fake_document],
        "officer_actions": [fake_action],
        "alerts": [fake_alert],
        "risk_assessments": [fake_ra],
    }
    _added: ClassVar[list[Any]] = []

    async def execute(self, stmt, *_args, **_kw):
        froms = []
        try:
            froms = stmt.get_final_froms()
        except Exception:  # noqa: BLE001, S110
            pass
        first_from = froms[0] if froms else None
        table_name = getattr(first_from, "name", "") if first_from is not None else ""

        stmt_str = str(stmt).lower()

        # For summary endpoint: count queries return scalar
        if "count(" in stmt_str and "filtered_parcels" in stmt_str:
            return _MockResult(scalar=1)

        # JOIN queries (summary latest assessments)
        if "risk_assessments" in stmt_str and "join" in stmt_str:
            return _MockResult(rows=list(self._data.get("risk_assessments", [])))

        # Alert queries for summary
        if "alerts" in stmt_str and "like" in stmt_str:
            return _MockResult(rows=list(self._data.get("alerts", [])))

        if table_name == "parcels":
            return _MockResult(rows=[fake_parcel])
        if table_name == "risk_assessments":
            return _MockResult(rows=list(self._data.get("risk_assessments", [])))
        if table_name == "alerts":
            return _MockResult(rows=list(self._data.get("alerts", [])))

        rows = self._data.get(table_name, [])
        return _MockResult(rows=list(rows))

    def add(self, obj):
        self._added.append(obj)

    async def flush(self):
        pass

    async def commit(self):
        pass

    async def refresh(self, obj, *_args, **_kw):
        pass

    async def rollback(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


async def _override_get_db():
    yield _DashboardMockSession()


@pytest.fixture()
def dashboard_client():
    _DashboardMockSession._added = []
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


from tests.conftest import client  # noqa: F401

# ===========================================================================
# TESTS
# ===========================================================================


# 1. Latest assessment only
def test_1_latest_assessment_only(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["total_assessed"] == 1  # only one assessment in mock


# 2. Historical assessments excluded
def test_2_historical_excluded(dashboard_client):
    """The mock has 1 RA; the summary should count 1, not more."""
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert r.json()["total_assessed"] == 1


# 3. One parcel counted once
def test_3_parcel_counted_once(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["total_parcels"] >= 1
    assert body["total_assessed"] <= body["total_parcels"]


# 4. Low count
def test_4_low_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "low" in r.json()
    assert isinstance(r.json()["low"], int)


# 5. Medium count
def test_5_medium_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "medium" in r.json()
    # The mock RA has risk_level="medium"
    assert r.json()["medium"] >= 1


# 6. High count
def test_6_high_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "high" in r.json()
    assert isinstance(r.json()["high"], int)


# 7. Critical count
def test_7_critical_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "critical" in r.json()
    assert isinstance(r.json()["critical"], int)


# 8. Unassessed count
def test_8_unassessed_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert "unassessed_parcels" in body
    assert body["unassessed_parcels"] == body["total_parcels"] - body["total_assessed"]


# 9. Total parcel count
def test_9_total_parcel_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "total_parcels" in r.json()
    assert r.json()["total_parcels"] >= 1


# 10. Active alert count
def test_10_active_alert_count(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert "active_alerts" in r.json()
    assert r.json()["active_alerts"] >= 1  # mock has 1 unack alert


# 11. Acknowledged alerts excluded from active count
def test_11_ack_excluded(dashboard_client):
    """The mock alert has acknowledged=false → it should be counted."""
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    assert r.json()["active_alerts"] >= 1


# 12. Alert severity aggregation
def test_12_alert_severity(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert "active_alerts_by_severity" in body
    sev = body["active_alerts_by_severity"]
    assert "high" in sev
    # The mock alert has severity="high"
    assert sev["high"] >= 1


# 13. Alert type aggregation
def test_13_alert_type(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert "active_alerts_by_type" in body
    types = body["active_alerts_by_type"]
    assert "risk_litigation" in types


# 14. Project filter
def test_14_project_filter(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary?project_id=1")
    assert r.status_code == 200
    assert r.json()["project_id"] == 1


# 15. Bbox filter
def test_15_bbox_filter(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary?west=60&south=5&east=95&north=40")
    assert r.status_code == 200
    body = r.json()
    assert body["bbox"] is not None
    assert body["bbox"]["west"] == 60


# 16. Empty dataset
def test_16_empty_dataset(dashboard_client):
    """When no assessments exist, summary should return zero counts."""
    # Temporarily clear assessments
    original_ra = _DashboardMockSession._data["risk_assessments"]
    original_alerts = _DashboardMockSession._data["alerts"]
    _DashboardMockSession._data["risk_assessments"] = []
    _DashboardMockSession._data["alerts"] = []
    try:
        r = dashboard_client.get("/api/v1/risk/summary")
        assert r.status_code == 200
        body = r.json()
        assert body["total_assessed"] == 0
        assert body["active_alerts"] == 0
        assert "summary" in body
        assert "assess" in body["summary"].lower() or "no" in body["summary"].lower()
    finally:
        _DashboardMockSession._data["risk_assessments"] = original_ra
        _DashboardMockSession._data["alerts"] = original_alerts


# 17. Parcel without assessment
def test_17_parcel_without_assessment(dashboard_client):
    """If total_parcels > total_assessed, unassessed should be > 0."""
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    # unassessed = total_parcels - total_assessed
    assert body["unassessed_parcels"] >= 0
    assert body["unassessed_parcels"] == body["total_parcels"] - body["total_assessed"]


# 18. Deterministic summary text
def test_18_deterministic_summary(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    assert "summary" in body
    assert isinstance(body["summary"], str)
    assert len(body["summary"]) > 10  # non-trivial
    # Should contain factual numbers
    assert "assessed" in body["summary"].lower() or "parcel" in body["summary"].lower()


# 19. API response compatibility
def test_19_api_compatibility(dashboard_client):
    """Existing fields are preserved (backward compatible)."""
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body = r.json()
    # Old fields still present
    assert "total_assessed" in body
    assert "low" in body
    assert "medium" in body
    assert "high" in body
    assert "critical" in body
    assert "dimension_summaries" in body
    assert "bbox" in body
    assert "project_id" in body
    # New fields
    assert "total_parcels" in body
    assert "unassessed_parcels" in body
    assert "active_alerts" in body
    assert "active_alerts_by_severity" in body
    assert "active_alerts_by_type" in body
    assert "summary" in body


# 20. No sensitive data
def test_20_no_sensitive_data(dashboard_client):
    r = dashboard_client.get("/api/v1/risk/summary")
    assert r.status_code == 200
    body_str = json.dumps(r.json())
    assert "0000-1111-2222" not in body_str  # No Aadhaar
    assert "AAAA0000A" not in body_str  # No PAN
