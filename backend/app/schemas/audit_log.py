"""Pydantic schemas for the AuditLog model.

AuditLog is read-only via the API — entries are appended by the
application layer, never edited by API clients. Only a response schema
is exposed.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditLog(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    action: str
    changes: str | None = None
    actor: str | None = None
    ip_address: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
