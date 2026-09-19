"""Hazard zones provider — flood zones + seismic zones.

Fixture-based MVP. Uses intersection spatial matching.
"""

from __future__ import annotations

from pathlib import Path

from app.intelligence_layer.config import CATEGORY_HAZARD
from app.intelligence_layer.providers.base import FixtureProvider

_FIXTURE_DIR = Path(__file__).resolve().parents[3] / "fixtures" / "intelligence"


class HazardProvider(FixtureProvider):
    """Provider for hazard zone intelligence (flood, seismic)."""

    fixture_path = _FIXTURE_DIR / "hazard_zones.geojson"
    source_id = "hazard_zones_v1"
    source_name = "India Hazard Zones"
    provider_name = "fixture"
    data_category = CATEGORY_HAZARD
    coverage = "synthetic"
    license = "fixture"
    access_method = "fixture_file"
    update_frequency = "static"

    def _spatial_mode(self) -> str:
        return "intersect"
