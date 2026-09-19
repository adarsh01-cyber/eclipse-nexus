"""Infrastructure proximity provider — highways + railways.

Fixture-based MVP. Uses proximity spatial matching with distance.
"""

from __future__ import annotations

from pathlib import Path

from app.intelligence_layer.config import CATEGORY_INFRASTRUCTURE
from app.intelligence_layer.providers.base import FixtureProvider

_FIXTURE_DIR = Path(__file__).resolve().parents[3] / "fixtures" / "intelligence"


class InfrastructureProvider(FixtureProvider):
    """Provider for infrastructure proximity intelligence."""

    fixture_path = _FIXTURE_DIR / "infrastructure.geojson"
    source_id = "infra_v1"
    source_name = "Infrastructure Proximity"
    provider_name = "fixture"
    data_category = CATEGORY_INFRASTRUCTURE
    coverage = "synthetic"
    license = "fixture"
    access_method = "fixture_file"
    update_frequency = "static"

    def _spatial_mode(self) -> str:
        return "proximity"

    def _proximity_threshold(self) -> float | None:
        # Use a generous default; specific thresholds are in fixture properties
        return 5000.0  # 5km — covers highway + railway proximity
