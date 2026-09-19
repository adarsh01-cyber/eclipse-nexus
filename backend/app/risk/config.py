"""Central registry for risk dimension weights, thresholds, and time windows.

All configurable values for the risk engine live here so they can be
audited and adjusted in one place. Weights sum to exactly 1.0; this is
verified at import time via ``_assert_weights_sum_to_one()``.

Authoritative source: docs/LAYER4_RISK_ENGINE_DESIGN.md §3, §7, §8.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Dimension weights — must sum to 1.0
# ---------------------------------------------------------------------------

RISK_DIMENSIONS: dict[str, dict[str, float | str]] = {
    "ownership": {"weight": 0.15, "label": "Ownership Risk"},
    "litigation": {"weight": 0.20, "label": "Litigation Risk"},
    "encumbrance": {"weight": 0.15, "label": "Encumbrance Risk"},
    "mutation": {"weight": 0.10, "label": "Mutation / Title-Chain Risk"},
    "compensation": {"weight": 0.10, "label": "Compensation Risk"},
    "payment": {"weight": 0.15, "label": "Payment Risk"},
    "document": {"weight": 0.05, "label": "Document / Verification Risk"},
    "geospatial": {"weight": 0.05, "label": "Geospatial Risk"},
    "procedural": {"weight": 0.05, "label": "Procedural / Action Risk"},
}

# ---------------------------------------------------------------------------
# Risk-level thresholds (score → level)
# ---------------------------------------------------------------------------

RISK_THRESHOLDS = {
    "low_max": 29,  # 0–29 → low
    "medium_max": 59,  # 30–59 → medium
    "high_max": 84,  # 60–84 → high
    # 85+ → critical
}

ALERT_THRESHOLD = 60  # dimension score ≥ 60 generates alert candidates


def risk_level_from_score(score: int) -> str:
    """Map a 0-100 score to a risk level string."""
    if score <= RISK_THRESHOLDS["low_max"]:
        return "low"
    if score <= RISK_THRESHOLDS["medium_max"]:
        return "medium"
    if score <= RISK_THRESHOLDS["high_max"]:
        return "high"
    return "critical"


# ---------------------------------------------------------------------------
# Time-window thresholds (in days)
# ---------------------------------------------------------------------------

STALE_ACTION_DAYS = 90  # No officer action in 90+ days → procedural risk
RECENT_MUTATION_DAYS = 365  # Mutation within 1 year → elevated risk
PAYMENT_DELAY_DAYS = 180  # Award unpaid for >6 months → elevated risk
LONG_PENDING_LITIGATION_DAYS = 730  # Case pending >2 years → elevated risk

# Ownership share tolerance — share_percentage is Numeric(5,2).
# A sum of 99.99 or 100.01 is within rounding tolerance of 100.00.
SHARE_SUM_TOLERANCE = 0.02

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _assert_weights_sum_to_one() -> None:
    total: float = 0.0
    for d in RISK_DIMENSIONS.values():
        total += float(d["weight"])  # type: ignore[arg-type]
    assert (
        abs(total - 1.0) < 1e-9
    ), f"Risk dimension weights must sum to 1.0; got {total}"


_assert_weights_sum_to_one()
