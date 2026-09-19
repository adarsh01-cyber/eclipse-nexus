"""Layer 7 Intelligence configuration.

Central registry for freshness thresholds, version constants, and
proximity distances. All configurable values live here.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Freshness thresholds (days)
# ---------------------------------------------------------------------------

FRESHNESS_CURRENT_DAYS = 30
FRESHNESS_RECENT_DAYS = 90

FRESHNESS_CURRENT = "CURRENT"
FRESHNESS_RECENT = "RECENT"
FRESHNESS_STALE = "STALE"
FRESHNESS_UNKNOWN = "UNKNOWN"

# ---------------------------------------------------------------------------
# Proximity thresholds (meters)
# ---------------------------------------------------------------------------

HIGHWAY_PROXIMITY_METERS = 500.0
RAILWAY_PROXIMITY_METERS = 500.0
WATER_BODY_PROXIMITY_METERS = 1000.0

# ---------------------------------------------------------------------------
# Severity levels (contextual — NOT risk levels)
# ---------------------------------------------------------------------------

SEVERITY_INFO = "info"
SEVERITY_ADVISORY = "advisory"
SEVERITY_CAUTION = "caution"

# ---------------------------------------------------------------------------
# Signal categories
# ---------------------------------------------------------------------------

CATEGORY_HAZARD = "HAZARD"
CATEGORY_ENVIRONMENT = "ENVIRONMENT"
CATEGORY_INFRASTRUCTURE = "INFRASTRUCTURE"

# ---------------------------------------------------------------------------
# Provider reliability
# ---------------------------------------------------------------------------

PROVIDER_RELIABILITY_FIXTURE = "fixture"
PROVIDER_RELIABILITY_VERIFIED = "verified"
PROVIDER_RELIABILITY_UNKNOWN = "unknown"

# ---------------------------------------------------------------------------
# Versioning
# ---------------------------------------------------------------------------

INTELLIGENCE_SCHEMA_VERSION = "7.1.0"
METHODOLOGY_VERSION = "7.1.0"
ENGINE_VERSION = "intelligence_engine_v1"
NORMALIZATION_VERSION = "norm_v1"
PROVIDER_VERSION = "fixture_v1"

# Synthetic fixture date — used for deterministic timestamps in fixtures.
# This ensures fixture-based tests are deterministic (no runtime clock).
FIXTURE_DATE_ISO = "2024-06-01T00:00:00Z"
