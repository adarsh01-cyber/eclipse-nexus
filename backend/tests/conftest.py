"""Shared pytest fixtures for the Eclipse Nexus backend.

The fixtures here provide:

* ``client`` – a FastAPI ``TestClient`` whose ``get_db`` dependency has
  been overridden with a fully-mocked async session that returns canned
  ORM rows. This lets us exercise the entire request → validation →
  response pipeline (including Pydantic serialization, CORS, error
  handling) without a live Postgres/PostGIS instance.

* ``fake_*`` – the canned ORM row objects returned by the mock session.

For live-DB integration tests (e.g. running migrations against a real
PostgreSQL+PostGIS), see ``scripts/smoke_test_parcel_api.py``.
"""

from __future__ import annotations

# Ensure backend root is importable when pytest is invoked from anywhere.
import sys
from datetime import UTC, date, datetime
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient
from geoalchemy2 import WKBElement
from shapely.geometry import Polygon

sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from app.db.session import get_db
from app.main import app
from app.models.alert import Alert as AlertModel
from app.models.award import Award as AwardModel
from app.models.document import Document as DocumentModel
from app.models.encumbrance import Encumbrance as EncumbranceModel
from app.models.litigation import LitigationCase as LitigationModel
from app.models.officer_action import OfficerAction as OfficerActionModel
from app.models.owner import Owner as OwnerModel
from app.models.parcel import Parcel as ParcelModel
from app.models.payment import Payment as PaymentModel
from app.models.project import Project as ProjectModel
from app.models.risk_assessment import RiskAssessment as RiskModel

# ---------------------------------------------------------------------------
# Canned ORM rows
# ---------------------------------------------------------------------------

_POLY = Polygon(
    [
        (78.0, 27.0),
        (78.01, 27.0),
        (78.01, 27.01),
        (78.0, 27.01),
        (78.0, 27.0),
    ]
)
_WKB = WKBElement(_POLY.wkb, srid=4326)


def _ts() -> datetime:
    return datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)


fake_project = ProjectModel(
    id=1,
    code="PROJ-001",
    name="Highway 44 Expansion",
    description="Acquisition for NH-44 widening",
    status="planning",
    budget_allocation=50_000_000.0,
    created_at=_ts(),
    updated_at=_ts(),
)


fake_parcel = ParcelModel(
    id=1,
    parcel_id="PARC001",
    project_id=1,
    owner_name="Ramesh Kumar",
    area_ha=2.5,
    geometry=_WKB,
    mutation_chain='{"2020-01-01": "Transfer from A to B"}',
    encumbrance="None",
    litigation="None",
    award_amount=500000.0,
    paid_amount=450000.0,
    satellite_change_alert=False,
    risk_score=20,
    ai_explanation="Low risk.",
    statutory_recommendation="Proceed.",
    officer_action="None",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_owner = OwnerModel(
    id=1,
    name="Ramesh Kumar",
    aadhaar_number="1234-5678-9012",
    pan_number="ABCDE1234F",
    phone="9876543210",
    email="ramesh@example.com",
    address="12 MG Road, Delhi",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_litigation = LitigationModel(
    id=1,
    parcel_id=1,
    case_number="CIV-2024-001",
    court_name="Delhi High Court",
    filed_date=date(2024, 2, 1),
    status="pending",
    summary="Boundary dispute.",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_encumbrance = EncumbranceModel(
    id=1,
    parcel_id=1,
    encumbrance_type="mortgage",
    description="Mortgage with Bank X",
    amount=300_000.0,
    status="active",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_award = AwardModel(
    id=1,
    parcel_id=1,
    award_number="AWD-2024-001",
    award_date=date(2024, 3, 1),
    award_amount=500_000.0,
    authority="NHAI",
    status="issued",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_payment = PaymentModel(
    id=1,
    award_id=1,
    payment_ref="RTGS-2024-001",
    payment_date=date(2024, 3, 15),
    amount=450_000.0,
    payment_mode="rtgs",
    status="completed",
    created_at=_ts(),
    updated_at=_ts(),
)


fake_risk = RiskModel(
    id=1,
    parcel_id=1,
    risk_score=20,
    risk_level="low",
    explanation="Low risk due to clear title.",
    assessed_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)


fake_alert = AlertModel(
    id=1,
    parcel_id=1,
    alert_type="satellite_change",
    severity="medium",
    description="Vegetation clearing detected.",
    triggered_at=_ts(),
    acknowledged=False,
    created_at=_ts(),
    updated_at=_ts(),
)


fake_document = DocumentModel(
    id=1,
    parcel_id=1,
    document_type="title_deed",
    file_ref="s3://eclipse/title-deed-parc001.pdf",
    file_size=1024 * 512,
    mime_type="application/pdf",
    uploaded_at=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)


fake_action = OfficerActionModel(
    id=1,
    parcel_id=1,
    officer_name="J. Verma",
    officer_designation="Tehsildar",
    action_type="inspection",
    action_details="Site visited on 2024-01-20.",
    action_date=_ts(),
    created_at=_ts(),
    updated_at=_ts(),
)


# ---------------------------------------------------------------------------
# Mock session
# ---------------------------------------------------------------------------


class _MockResult:
    """A stand-in for SQLAlchemy ``Result`` that returns canned rows."""

    def __init__(self, rows: list[Any]):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class MockSession:
    """Async session that returns canned rows keyed by query model.

    Detection is done by inspecting ``select_stmt.column(s)`` — we look
    at the FROM-clause entity to decide which canned rows to return.
    For nested-parcel routes (litigation, encumbrances, ...), the
    endpoint first selects the Parcel, then selects the child model;
    the mock returns the appropriate rows for each call.
    """

    # Map model-table-name -> canned rows. Multiple copies are kept so
    # the second call (listing children) returns the right shape.
    _table_rows: ClassVar[dict[str, list[Any]]] = {
        "projects": [fake_project],
        "parcels": [fake_parcel],
        "owners": [fake_owner],
        "litigation_cases": [fake_litigation],
        "encumbrances": [fake_encumbrance],
        "awards": [fake_award],
        "payments": [fake_payment],
        "risk_assessments": [fake_risk],
        "alerts": [fake_alert],
        "documents": [fake_document],
        "officer_actions": [fake_action],
    }

    async def execute(self, stmt, *_args, **_kw):
        # Resolve the table the query is selecting from.
        # ``select(Model)`` and ``select(Model).where(...)`` both expose
        # the underlying Table via ``get_final_froms()``. We grab the
        # first from-clause's ``.name`` (the actual table name like
        # ``"parcels"``, ``"alerts"``, etc.) — that's the key into
        # ``_table_rows`` so we don't need to convert class names.
        try:
            froms = stmt.get_final_froms()
            if not froms:
                return _MockResult([])
            table_name = froms[0].name
        except Exception:  # noqa: BLE001 — defensive on arbitrary SA stmt shapes
            return _MockResult([])

        rows = self._table_rows.get(table_name, [])
        return _MockResult(list(rows))

    def add(self, *_args, **_kw):
        pass

    async def commit(self):
        pass

    async def refresh(self, obj, *_args, **_kw):
        # Mimic what the DB would do: assign an id on insert.
        if obj is not None and getattr(obj, "id", None) is None:
            obj.id = 999
        if obj is not None and getattr(obj, "geometry", None) is None:
            obj.geometry = _WKB

    async def rollback(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


async def _override_get_db():
    yield MockSession()


@pytest.fixture()
def client():
    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
