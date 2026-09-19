"""Tests for the Layer 1 synthetic seed.

These tests exercise ``seeds.seed_layer1`` without touching a live
database:

1. ``test_seed_set_builds_successfully`` — the seed set constructs.
2. ``test_seed_counts_meet_requirements`` — every entity meets or exceeds
   the Layer 1 minimums (3 projects, 15+ parcels, ...).
3. ``test_fk_validation_passes`` — every FK reference is valid.
4. ``test_all_six_scenarios_represented`` — CLEAN, MUTATION_RISK,
   LITIGATION_RISK, ENCUMBRANCE_RISK, PAYMENT_RISK, MIXED_RISK each
   have parcels.
5. ``test_no_real_pii`` — every owner name starts with "Test Owner "
   (synthetic-data guard).
6. ``test_payments_sum_less_than_or_equal_award_amount`` — payment
   amounts per award don't exceed the award amount.
7. ``test_share_percentage_sums_within_parcel`` — for each parcel,
   the total share across its ParcelOwner rows is between 0 and 100.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date

import pytest

from seeds.seed_layer1 import SCENARIOS, build_seed_set, validate_foreign_keys


@pytest.fixture(scope="module")
def seed():
    return build_seed_set()


def test_seed_set_builds_successfully(seed):
    """The seed set constructs without raising."""
    assert seed is not None
    assert len(seed.projects) > 0


def test_seed_counts_meet_requirements(seed):
    """Every entity must meet or exceed the Layer 1 minimum."""
    counts = seed.counts()
    assert counts["projects"] >= 3, "need 3 projects"
    assert counts["parcels"] >= 15, "need 15+ parcels"
    assert counts["owners"] >= 2, "need multiple owners"
    assert (
        counts["parcel_owners"] >= counts["parcels"]
    ), "every parcel should have at least one owner link"
    assert counts["mutations"] >= 1, "need mutation records"
    assert counts["encumbrances"] >= 1, "need encumbrances"
    assert counts["litigation_cases"] >= 1, "need litigation cases"
    assert counts["awards"] >= 1, "need awards"
    assert counts["payments"] >= 1, "need payments"
    assert (
        counts["risk_assessments"] >= counts["parcels"]
    ), "need at least one risk assessment per parcel"
    assert counts["alerts"] >= 1, "need alerts"
    assert counts["documents"] >= 1, "need documents"
    assert counts["officer_actions"] >= 1, "need officer actions"


def test_fk_validation_passes(seed):
    """No FK violations in the seed set."""
    errors = validate_foreign_keys(seed)
    assert errors == [], (
        f"FK validation failed with {len(errors)} errors; " f"first 5: {errors[:5]}"
    )


def test_all_six_scenarios_represented(seed):
    """Every scenario in SCENARIOS must have at least one parcel."""
    seen = set()
    for p in seed.parcels:
        scenario = json.loads(p["mutation_chain"])["scenario"]
        seen.add(scenario)
    for required in SCENARIOS:
        assert required in seen, f"Scenario {required} has no parcels"


def test_three_parcels_per_scenario(seed):
    """Each scenario should have exactly 3 parcels (3 × 6 = 18)."""
    counts = defaultdict(int)
    for p in seed.parcels:
        scenario = json.loads(p["mutation_chain"])["scenario"]
        counts[scenario] += 1
    for scenario in SCENARIOS:
        assert (
            counts[scenario] == 3
        ), f"Scenario {scenario} has {counts[scenario]} parcels, expected 3"


def test_no_real_pii(seed):
    """Every owner name must be synthetic (start with 'Test Owner ')."""
    for owner in seed.owners:
        assert owner["name"].startswith(
            "Test Owner "
        ), f"Owner {owner['id']} name {owner['name']!r} looks like real PII"
        # Aadhaar and PAN should also look synthetic
        assert owner["aadhaar_number"].startswith(
            "0000-1111-"
        ), f"Owner {owner['id']} aadhaar looks real: {owner['aadhaar_number']}"


def test_payments_sum_le_award_amount(seed):
    """Total payments against an award should not exceed the award amount."""
    award_amount = {a["id"]: float(a["award_amount"]) for a in seed.awards}
    paid_by_award = defaultdict(float)
    for pay in seed.payments:
        paid_by_award[pay["award_id"]] += float(pay["amount"])
    for award_id, total_paid in paid_by_award.items():
        assert (
            total_paid <= award_amount[award_id] + 1.0
        ), f"Award {award_id}: paid {total_paid} > award {award_amount[award_id]}"


def test_share_percentage_sums_within_parcel(seed):
    """Per-parcel owner shares should sum to between 0 and 100 inclusive."""
    share_by_parcel = defaultdict(float)
    for po in seed.parcel_owners:
        share_by_parcel[po["parcel_id"]] += float(po["share_percentage"])
    for parcel_id, total in share_by_parcel.items():
        # We allow parcels with a single 100% owner OR multiple owners
        # whose shares sum to 100; in the seed the multi-owner rows may
        # sum slightly under 100 due to rounding (e.g. 3 × 33.33 = 99.99).
        assert (
            0 <= total <= 100.0 + 0.05
        ), f"Parcel {parcel_id}: shares sum to {total}, expected [0, 100]"


def test_clean_parcels_have_no_encumbrances_or_litigation(seed):
    """CLEAN scenario parcels must have zero encumbrances and litigation."""
    clean_parcel_ids = {
        p["id"]
        for p in seed.parcels
        if json.loads(p["mutation_chain"])["scenario"] == "CLEAN"
    }
    for enc in seed.encumbrances:
        assert (
            enc["parcel_id"] not in clean_parcel_ids
        ), f"CLEAN parcel {enc['parcel_id']} has an encumbrance"
    for lit in seed.litigation_cases:
        assert (
            lit["parcel_id"] not in clean_parcel_ids
        ), f"CLEAN parcel {lit['parcel_id']} has litigation"


def test_mixed_risk_parcels_have_no_payments(seed):
    """MIXED_RISK scenario parcels must have zero payments (worst case)."""
    mixed_parcel_ids = {
        p["id"]
        for p in seed.parcels
        if json.loads(p["mutation_chain"])["scenario"] == "MIXED_RISK"
    }
    mixed_award_ids = {
        a["id"] for a in seed.awards if a["parcel_id"] in mixed_parcel_ids
    }
    for pay in seed.payments:
        assert (
            pay["award_id"] not in mixed_award_ids
        ), f"MIXED_RISK award {pay['award_id']} has a payment"


def test_payment_risk_parcels_have_partial_payments(seed):
    """PAYMENT_RISK parcels must have more than one payment each."""
    risk_parcel_ids = {
        p["id"]
        for p in seed.parcels
        if json.loads(p["mutation_chain"])["scenario"] == "PAYMENT_RISK"
    }
    risk_award_ids = {a["id"] for a in seed.awards if a["parcel_id"] in risk_parcel_ids}
    payments_per_award = defaultdict(int)
    for pay in seed.payments:
        if pay["award_id"] in risk_award_ids:
            payments_per_award[pay["award_id"]] += 1
    for award_id, count in payments_per_award.items():
        assert (
            count >= 2
        ), f"PAYMENT_RISK award {award_id} has {count} payments, expected >= 2"


def test_risk_assessment_scores_in_range(seed):
    """All risk scores must be 0-100 (DB CHECK constraint mirror)."""
    for ra in seed.risk_assessments:
        assert (
            0 <= ra["risk_score"] <= 100
        ), f"RiskAssessment id={ra['id']} score={ra['risk_score']} out of range"


def test_dates_are_valid(seed):
    """All date / datetime fields must be valid date objects."""
    for p in seed.parcels:
        assert isinstance(p["created_at"], date)
        assert isinstance(p["updated_at"], date)
    for o in seed.owners:
        assert isinstance(o["created_at"], date)


def test_unique_parcel_ids(seed):
    """All parcel_id strings must be unique (DB UNIQUE constraint mirror)."""
    ids = [p["parcel_id"] for p in seed.parcels]
    assert len(set(ids)) == len(ids), "duplicate parcel_id values"


def test_unique_owner_aadhaar(seed):
    """All aadhaar numbers must be unique (DB UNIQUE constraint mirror)."""
    aadhaars = [o["aadhaar_number"] for o in seed.owners]
    assert len(set(aadhaars)) == len(aadhaars), "duplicate aadhaar numbers"


def test_unique_award_numbers(seed):
    """All award_number strings must be unique."""
    nums = [a["award_number"] for a in seed.awards]
    assert len(set(nums)) == len(nums), "duplicate award_number values"


def test_unique_payment_refs(seed):
    """All payment_ref strings must be unique."""
    refs = [p["payment_ref"] for p in seed.payments]
    assert len(set(refs)) == len(refs), "duplicate payment_ref values"
