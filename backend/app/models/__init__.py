"""SQLAlchemy ORM models package.

Importing this package imports every model module so that:

* Alembic's ``env.py`` can autogenerate migrations against ``Base.metadata``.
* Any caller that does ``from app.models import Base`` gets all tables
  registered on the metadata.

Layer 1 domain entities:

* Project            — groups parcels for a single acquisition initiative
* Parcel             — central land unit (extended)
* Owner              — legal owner of one or more parcels
* ParcelOwner        — junction Parcel <-> Owner (share %, role)
* Mutation           — recorded title/ownership change
* Encumbrance        — mortgage / lien / easement against a parcel
* LitigationCase     — a court case involving a parcel
* Award              — formal acquisition award
* Payment            — disbursement against an award
* RiskAssessment     — point-in-time risk snapshot
* Alert              — automated signal (satellite/dispute/encroachment)
* Document           — uploaded file metadata
* OfficerAction      — recorded officer action (inspection/notice/decision)
* AuditLog           — generic append-only audit trail

Layer 5 / Step 3 entities:

* DocumentEvidence   — persisted extraction result (one row per extraction)
"""

from app.db.session import Base  # re-export for convenience
from app.models.alert import Alert
from app.models.audit_log import AuditLog
from app.models.award import Award
from app.models.document import Document
from app.models.document_evidence import DocumentEvidence
from app.models.encumbrance import Encumbrance
from app.models.litigation import LitigationCase
from app.models.mixins import TimestampMixin
from app.models.mutation import Mutation
from app.models.officer_action import OfficerAction
from app.models.owner import Owner
from app.models.parcel import Parcel
from app.models.parcel_owner import ParcelOwner
from app.models.payment import Payment
from app.models.project import Project
from app.models.risk_assessment import RiskAssessment

__all__ = [
    "Alert",
    "AuditLog",
    "Award",
    "Base",
    "Document",
    "DocumentEvidence",
    "Encumbrance",
    "LitigationCase",
    "Mutation",
    "OfficerAction",
    "Owner",
    "Parcel",
    "ParcelOwner",
    "Payment",
    "Project",
    "RiskAssessment",
    "TimestampMixin",
]
