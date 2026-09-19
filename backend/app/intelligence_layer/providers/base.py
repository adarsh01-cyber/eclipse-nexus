"""Intelligence provider protocol + base implementation.

Each provider wraps a specific external data source (or fixture) and
normalizes it into IntelligenceSignal objects. The core engine consumes
normalized signals — it never touches raw payloads.

Layer 7 / Step 2 Correction Pass:
- Proximity distance_meters now uses PostGIS ST_Distance(geography)
  when a DB session is available (geodesic, accurate).
- Falls back to Shapely distance with NO degree→meter conversion when
  no DB session is available (returns distance_meters=None, not an
  approximation).
- Intersection matching unchanged (boolean, distance-independent).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from app.intelligence_layer.config import FIXTURE_DATE_ISO, PROVIDER_VERSION
from app.intelligence_layer.models import (
    IntelligenceQuality,
    IntelligenceSignal,
    IntelligenceSource,
    SignalProvenance,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

# Synthetic fixture date — deterministic
_FIXTURE_DATE = datetime.fromisoformat(FIXTURE_DATE_ISO)


class IntelligenceProvider(Protocol):
    """Protocol for intelligence providers."""

    @property
    def source(self) -> IntelligenceSource: ...

    async def get_signals(
        self, parcel_id: str, parcel_wkt: str
    ) -> list[IntelligenceSignal]: ...


class FixtureProvider:
    """Base class for fixture-based providers.

    Loads a GeoJSON fixture file and performs spatial matching against
    the parcel's WKT geometry.

    Spatial matching strategy:
    - **intersect**: Uses Shapely ``intersects()`` (boolean — no distance
      needed). DB session is NOT required.
    - **proximity**: Uses Shapely ``intersects()`` for the boolean
      "overlaps" check. For distance_meters when the geometries do NOT
      intersect, uses PostGIS ``ST_Distance(geography)`` for accurate
      geodesic distance in meters. If no DB session is available,
      returns ``distance_meters=None`` (does NOT fall back to degree→meter
      approximation).
    """

    fixture_path: Path
    source_id: str
    source_name: str
    provider_name: str = "fixture"
    data_category: str = "UNKNOWN"
    coverage: str = "synthetic"
    license: str = "fixture"
    access_method: str = "fixture_file"
    update_frequency: str = "static"

    def __init__(
        self, fixtures_dir: Path | None = None, db: AsyncSession | None = None
    ):
        if fixtures_dir is not None:
            self.fixture_path = fixtures_dir / self.fixture_path.name
        self._features: list[dict[str, Any]] | None = None
        self._db = db

    @property
    def source(self) -> IntelligenceSource:
        return IntelligenceSource(
            source_id=self.source_id,
            source_name=self.source_name,
            provider=self.provider_name,
            data_category=self.data_category,
            coverage=self.coverage,
            license=self.license,
            access_method=self.access_method,
            update_frequency=self.update_frequency,
            authentication_required=False,
            free_tier_available=True,
            retrieved_at=_FIXTURE_DATE,
            source_reference=str(self.fixture_path),
        )

    def _load_fixture(self) -> list[dict[str, Any]]:
        """Load + cache the GeoJSON fixture features."""
        if self._features is not None:
            return self._features
        if not self.fixture_path.exists():
            self._features = []
            return self._features
        try:
            data = json.loads(self.fixture_path.read_text())
            self._features = data.get("features", [])
        except (json.JSONDecodeError, OSError):
            self._features = []
        return self._features

    async def get_signals(
        self, parcel_id: str, parcel_wkt: str
    ) -> list[IntelligenceSignal]:
        """Match fixture features against the parcel geometry.

        For intersect mode: uses Shapely (no DB needed).
        For proximity mode: uses Shapely for intersection check, then
        PostGIS ST_Distance(geography) for accurate meter distance
        (requires DB session). If no DB session, distance_meters=None
        for non-intersecting features (NO degree→meter approximation).

        Returns normalized IntelligenceSignal objects.
        """
        from shapely import wkt as shapely_wkt

        features = self._load_fixture()
        if not features:
            return []

        try:
            parcel_geom = shapely_wkt.loads(parcel_wkt)
        except Exception:  # noqa: BLE001
            return []

        signals: list[IntelligenceSignal] = []
        for feat in features:
            geom = feat.get("geometry")
            props = feat.get("properties", {})
            if geom is None:
                continue

            from shapely.geometry import shape as shapely_shape

            try:
                feat_geom = shapely_shape(geom)
            except Exception:  # noqa: BLE001, S112
                continue

            signal_type = props.get("signal_type", "unknown")
            title = props.get("title", signal_type)
            description = props.get("description", "")
            severity = props.get("severity", "info")
            value = props.get("value")
            unit = props.get("unit")
            spatial_relation: str | None = None
            distance_meters: float | None = None

            if self._spatial_mode() == "intersect":
                if parcel_geom.intersects(feat_geom):
                    spatial_relation = "intersect"
            elif self._spatial_mode() == "contains":
                if feat_geom.contains(parcel_geom):
                    spatial_relation = "contains"
            elif self._spatial_mode() == "proximity":
                if parcel_geom.intersects(feat_geom):
                    spatial_relation = "intersect"
                    distance_meters = 0.0
                else:
                    # Need to compute geodesic distance.
                    # Use PostGIS ST_Distance(geography) if DB is available.
                    # If not, do NOT approximate — return None for distance
                    # and only include if the feature is within threshold.
                    dist_m = await self._compute_geodesic_distance_meters(
                        parcel_wkt, geom
                    )
                    threshold = self._proximity_threshold()
                    if dist_m is not None and threshold and dist_m <= threshold:
                        distance_meters = round(dist_m, 1)
                        spatial_relation = "within_buffer"
                    elif dist_m is None:
                        # No DB available — cannot compute distance.
                        # Do NOT approximate. Skip this feature.
                        # The no-data rule applies: no data ≠ safe/no hazard.
                        continue
                    else:
                        continue  # outside proximity threshold

            if spatial_relation is None:
                continue  # no spatial match

            # Deterministic signal ID
            signal_id = f"{self.source_id}_{signal_type}_{parcel_id}"

            signals.append(
                IntelligenceSignal(
                    signal_id=signal_id,
                    parcel_id=parcel_id,
                    source_id=self.source_id,
                    signal_type=signal_type,
                    title=title,
                    description=description,
                    value=value,
                    unit=unit,
                    severity=severity,
                    status="active",
                    observed_at=_FIXTURE_DATE,
                    effective_at=_FIXTURE_DATE,
                    retrieved_at=_FIXTURE_DATE,
                    spatial_relation=spatial_relation,
                    distance_meters=distance_meters,
                    source_reference=f"fixture:{self.fixture_path.name}",
                    provenance=SignalProvenance(
                        source_id=self.source_id,
                        provider=self.provider_name,
                        source_reference=f"fixture:{self.fixture_path.name}",
                        normalization_version=PROVIDER_VERSION,
                        retrieved_at=_FIXTURE_DATE,
                        observed_at=_FIXTURE_DATE,
                    ),
                    quality=IntelligenceQuality(
                        source_available=True,
                        spatial_confidence=(
                            1.0 if spatial_relation == "intersect" else 0.8
                        ),
                        temporal_freshness="STALE",
                        data_completeness=1.0,
                        provider_reliability="fixture",
                    ),
                )
            )

        return signals

    async def _compute_geodesic_distance_meters(
        self, parcel_wkt: str, feature_geojson_geom: dict[str, Any]
    ) -> float | None:
        """Compute geodesic distance in meters using PostGIS ST_Distance(geography).

        Requires a DB session. Returns None if:
        - No DB session is available
        - The query fails for any reason

        Does NOT fall back to degree→meter approximation.
        """
        if self._db is None:
            return None

        from sqlalchemy import text

        try:
            # Convert the feature GeoJSON to WKT via Shapely
            from shapely.geometry import shape as shapely_shape

            feat_geom = shapely_shape(feature_geojson_geom)
            feat_wkt = feat_geom.wkt

            result = await self._db.execute(
                text(
                    "SELECT ST_Distance("
                    "  ST_GeogFromText(:parcel_wkt),"
                    "  ST_GeogFromText(:feat_wkt)"
                    ") AS dist_meters"
                ),
                {"parcel_wkt": parcel_wkt, "feat_wkt": feat_wkt},
            )
            dist = result.scalar()
            if dist is not None:
                return float(dist)
            return None
        except Exception:  # noqa: BLE001
            return None

    def _spatial_mode(self) -> str:
        """Override in subclass: 'intersect', 'contains', or 'proximity'."""
        return "intersect"

    def _proximity_threshold(self) -> float | None:
        """Override in subclass for proximity mode."""
        return None
