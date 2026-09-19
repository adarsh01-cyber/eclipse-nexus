"""Environment zones provider — forest reserves + water body proximity.

Fixture-based MVP. Uses intersection + proximity spatial matching.
"""

from __future__ import annotations

from pathlib import Path

from app.intelligence_layer.config import (
    CATEGORY_ENVIRONMENT,
    WATER_BODY_PROXIMITY_METERS,
)
from app.intelligence_layer.providers.base import FixtureProvider

_FIXTURE_DIR = Path(__file__).resolve().parents[3] / "fixtures" / "intelligence"


class EnvironmentProvider(FixtureProvider):
    """Provider for environmental zone intelligence."""

    fixture_path = _FIXTURE_DIR / "environment_zones.geojson"
    source_id = "env_zones_v1"
    source_name = "Environmental Protected Areas"
    provider_name = "fixture"
    data_category = CATEGORY_ENVIRONMENT
    coverage = "synthetic"
    license = "fixture"
    access_method = "fixture_file"
    update_frequency = "static"

    def _spatial_mode(self) -> str:
        return "proximity"

    def _proximity_threshold(self) -> float | None:
        return WATER_BODY_PROXIMITY_METERS
