"""Intelligence Engine — deterministic, read-only computation.

Layer 7 / Step 2

Loads parcel geometry, invokes registered providers, normalizes signals,
and assembles an IntelligenceSnapshot. The engine is READ-ONLY — it
never writes to the database, calls RiskEngine, or modifies DecisionEngine.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.intelligence_layer.config import (
    ENGINE_VERSION,
    METHODOLOGY_VERSION,
    NORMALIZATION_VERSION,
)
from app.intelligence_layer.models import (
    IntelligenceSignal,
    IntelligenceSnapshot,
    IntelligenceSnapshotProvenance,
    IntelligenceSource,
    IntelligenceSummary,
)
from app.intelligence_layer.providers.base import FixtureProvider
from app.intelligence_layer.providers.environment_provider import EnvironmentProvider
from app.intelligence_layer.providers.hazard_provider import HazardProvider
from app.intelligence_layer.providers.infrastructure_provider import (
    InfrastructureProvider,
)
from app.models.parcel import Parcel as ParcelModel


class IntelligenceEngine:
    """Deterministic, read-only intelligence computation engine."""

    def __init__(self, db: AsyncSession):
        self._db = db
        self._providers: list[FixtureProvider] = [
            HazardProvider(db=db),
            EnvironmentProvider(db=db),
            InfrastructureProvider(db=db),
        ]

    async def assess(self, parcel_id_str: str) -> IntelligenceSnapshot | None:
        """Compute an IntelligenceSnapshot for a parcel.

        Returns None if the parcel does not exist.
        """
        # 1. Load parcel + geometry WKT
        result = await self._db.execute(
            select(ParcelModel).where(ParcelModel.parcel_id == parcel_id_str)
        )
        parcel = result.scalar_one_or_none()
        if parcel is None:
            return None

        # Get WKT from PostGIS
        wkt_result = await self._db.execute(
            text("SELECT ST_AsText(geometry) FROM parcels WHERE id = :pid"),
            {"pid": int(parcel.id)},  # type: ignore[arg-type]
        )
        parcel_wkt = wkt_result.scalar()
        if not parcel_wkt:
            parcel_wkt = "POLYGON EMPTY"

        # 2. Invoke providers
        all_signals: list[IntelligenceSignal] = []
        sources: list[IntelligenceSource] = []

        for provider in self._providers:
            sources.append(provider.source)
            try:
                signals = await provider.get_signals(parcel_id_str, str(parcel_wkt))
                all_signals.extend(signals)
            except Exception:  # noqa: BLE001, S110 — graceful degradation
                pass  # Provider failed — no signals from it

        # 3. Deterministic sort
        all_signals.sort(key=lambda s: (s.source_id, s.signal_type, s.signal_id))

        # 4. Build summary
        by_category: dict[str, int] = {}
        by_severity: dict[str, int] = {}
        for sig in all_signals:
            # Find category from source
            for src in sources:
                if src.source_id == sig.source_id:
                    by_category[src.data_category] = (
                        by_category.get(src.data_category, 0) + 1
                    )
                    break
            by_severity[sig.severity] = by_severity.get(sig.severity, 0) + 1

        summary = IntelligenceSummary(
            total_signals=len(all_signals),
            by_category=by_category,
            by_severity=by_severity,
        )

        # 5. Build provenance
        provenance = IntelligenceSnapshotProvenance(
            methodology_version=METHODOLOGY_VERSION,
            engine_version=ENGINE_VERSION,
            sources_consulted=[s.source_id for s in sources],
            normalization_version=NORMALIZATION_VERSION,
        )

        return IntelligenceSnapshot(
            parcel_id=parcel_id_str,
            generated_at=datetime.now(UTC),
            signals=all_signals,
            sources=sources,
            summary=summary,
            provenance=provenance,
            methodology_version=METHODOLOGY_VERSION,
        )
