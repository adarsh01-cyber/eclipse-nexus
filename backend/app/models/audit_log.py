"""AuditLog entity — a generic append-only audit trail for any table.

AuditLog intentionally does NOT have a foreign key to any specific table.
Instead, it stores ``entity_type`` (table name) and ``entity_id`` (PK
value), allowing it to audit any record in the database without schema
changes when new tables are added.
"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, Integer, String, Text, func

from app.db.session import Base


class AuditLog(Base):
    """An immutable audit-log entry.

    Note: this model deliberately does NOT use ``TimestampMixin`` —
    audit logs are write-once, so ``updated_at`` would be meaningless.
    Only ``created_at`` is recorded.
    """

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    entity_type = Column(String(50), nullable=False, index=True)
    entity_id = Column(Integer, nullable=False, index=True)
    action = Column(
        String(50),
        nullable=False,
        index=True,
    )  # create / update / delete
    changes = Column(Text)  # JSON-serialised diff of changed fields
    actor = Column(String(200), index=True)  # user id or "system"
    ip_address = Column(String(45))  # IPv4 or IPv6
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<AuditLog {self.action!r} on " f"{self.entity_type!r}#{self.entity_id}>"
        )
