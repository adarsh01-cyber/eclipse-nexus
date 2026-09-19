"""Pydantic models for Layer 7 Intelligence.

Pure data containers — no database interaction. The IntelligenceEngine
produces an IntelligenceSnapshot and the API returns it.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SignalProvenance(BaseModel):
    """Per-signal provenance."""

    source_id: str
    provider: str
    source_reference: str | None = None
    normalization_version: str
    retrieved_at: datetime
    observed_at: datetime | None = None
    model_config = ConfigDict(extra="forbid")


class IntelligenceQuality(BaseModel):
    """Quality of an intelligence signal — distinct from Layer 5 EvidenceQuality."""

    source_available: bool = True
    spatial_confidence: float = Field(1.0, ge=0.0, le=1.0)
    temporal_freshness: str = "UNKNOWN"
    data_completeness: float = Field(1.0, ge=0.0, le=1.0)
    provider_reliability: str = "unknown"
    model_config = ConfigDict(extra="forbid")


class IntelligenceSignal(BaseModel):
    """One normalized piece of contextual intelligence for a parcel."""

    signal_id: str
    parcel_id: str
    source_id: str
    signal_type: str
    title: str
    description: str
    value: str | float | bool | None = None
    unit: str | None = None
    severity: str = "info"
    status: str = "active"
    observed_at: datetime | None = None
    effective_at: datetime | None = None
    retrieved_at: datetime
    spatial_relation: str | None = None
    distance_meters: float | None = None
    source_reference: str | None = None
    provenance: SignalProvenance
    quality: IntelligenceQuality
    model_config = ConfigDict(extra="forbid")


class IntelligenceSource(BaseModel):
    """Metadata about an external data source."""

    source_id: str
    source_name: str
    provider: str
    data_category: str
    coverage: str
    license: str
    access_method: str
    update_frequency: str
    authentication_required: bool = False
    free_tier_available: bool = True
    retrieved_at: datetime
    source_reference: str | None = None
    model_config = ConfigDict(extra="forbid")


class IntelligenceSummary(BaseModel):
    """Summary of signals in a snapshot."""

    total_signals: int = 0
    by_category: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    model_config = ConfigDict(extra="forbid")


class IntelligenceSnapshotProvenance(BaseModel):
    """Snapshot-level provenance."""

    methodology_version: str
    engine_version: str
    sources_consulted: list[str] = Field(default_factory=list)
    normalization_version: str
    model_config = ConfigDict(extra="forbid")


class IntelligenceSnapshot(BaseModel):
    """All intelligence signals for one parcel, assembled for display."""

    parcel_id: str
    generated_at: datetime
    signals: list[IntelligenceSignal] = Field(default_factory=list)
    sources: list[IntelligenceSource] = Field(default_factory=list)
    summary: IntelligenceSummary = Field(default_factory=IntelligenceSummary)
    provenance: IntelligenceSnapshotProvenance
    methodology_version: str
    model_config = ConfigDict(extra="forbid")
