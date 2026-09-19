"""Shared Pydantic schema utilities used across the Eclipse Nexus API."""

from __future__ import annotations

from typing import Any

from geoalchemy2 import WKBElement, WKTElement
from geoalchemy2.shape import to_shape


def serialize_geometry(value: Any) -> Any:
    """Convert a PostGIS ``WKBElement`` / ``WKTElement`` to a GeoJSON dict.

    Returns ``None`` when the column is NULL. Falls back to the raw value
    for any other input so create/update flows that accept a GeoJSON
    string are unaffected on input.
    """
    if value is None:
        return None
    if isinstance(value, (WKBElement, WKTElement)):
        try:
            return to_shape(value).__geo_interface__
        except (ValueError, TypeError):
            return value
    return value
