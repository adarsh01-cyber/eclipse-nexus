"""Decision Intelligence configuration.

Central registry for decision-state thresholds, methodology version,
and engine version. All constants live here so they can be audited
in one place.

Authoritative source: docs/LAYER6_DECISION_INTELLIGENCE_ARCHITECTURE.md
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Decision-state thresholds (DOCUMENTED — not invented silently)
# ---------------------------------------------------------------------------

# A RiskEngine dimension score >= BLOCKING_THRESHOLD triggers a
# BLOCKED decision state. Chosen to be above ALERT_THRESHOLD (60)
# so that "blocking" is reserved for critical-level risk only.
BLOCKING_THRESHOLD = 80

# A dimension score >= REVIEW_THRESHOLD triggers a REVIEW_REQUIRED
# classification. Matches Layer 4's ALERT_THRESHOLD — a dimension
# at or above 60 generates alerts AND requires human review.
REVIEW_THRESHOLD = 60

# ---------------------------------------------------------------------------
# Decision states (deterministic, with explicit precedence)
# ---------------------------------------------------------------------------

STATE_BLOCKED = "BLOCKED"
STATE_INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
STATE_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATE_READY_FOR_REVIEW = "READY_FOR_REVIEW"

# Precedence order (highest first)
STATE_PRECEDENCE = [
    STATE_BLOCKED,
    STATE_INSUFFICIENT_INFORMATION,
    STATE_REVIEW_REQUIRED,
    STATE_READY_FOR_REVIEW,
]

# ---------------------------------------------------------------------------
# Factor classifications
# ---------------------------------------------------------------------------

CLASSIFICATION_BLOCKING = "blocking"
CLASSIFICATION_REVIEW = "review"
CLASSIFICATION_INFORMATIONAL = "informational"

# ---------------------------------------------------------------------------
# Factor statuses
# ---------------------------------------------------------------------------

STATUS_VERIFIED_CLEAR = "verified_clear"
STATUS_VERIFIED_RISK = "verified_risk"
STATUS_NOT_VERIFIED = "not_verified"
STATUS_INSUFFICIENT_DATA = "insufficient_data"

# ---------------------------------------------------------------------------
# Methodology / engine version
# ---------------------------------------------------------------------------

METHODOLOGY_VERSION = "6.1.0"
ENGINE_VERSION = "decision_engine_v1"
