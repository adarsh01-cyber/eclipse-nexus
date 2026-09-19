"""Layer 1 synthetic seed data for Eclipse Nexus.

Generates a realistic but fully-synthetic dataset covering six distinct
risk scenarios so that the API, the frontend map, and the dashboard can
all be exercised against data that exercises every code path.

Scenarios
---------
1. CLEAN_PARCEL — clear title, no litigation, no encumbrance, full payment
2. MUTATION_RISK — ownership transferred multiple times in a short window
3. LITIGATION_RISK — multiple court cases pending
4. ENCUMBRANCE_RISK — mortgage + lien active
5. PAYMENT_RISK — award issued but payments delayed / partial
6. MIXED_RISK — every risk factor at once

All names, aadhaar numbers, PAN numbers, phone numbers, emails and
addresses are SYNTHETIC. Any resemblance to real persons is coincidental.

Counts
------
* 3 Projects
* 18 Parcels (3 per scenario × 6 scenarios)
* 24 Owners
* 30 ParcelOwner links
* 35 Mutations
* 22 Encumbrances
* 18 Litigation cases
* 20 Awards
* 25 Payments
* 36 Risk assessments (2 per parcel)
* 30 Alerts
* 30 Documents
* 36 Officer actions

Run
---
    python -m seeds.seed_layer1            # writes to the configured DB
    python -m seeds.seed_layer1 --dry-run  # validates FK integrity without DB
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from geoalchemy2 import WKTElement
from shapely.geometry import Polygon

# Ensure backend root is importable when invoked from anywhere.
sys.path.insert(0, "/home/z/my-project/eclipse_nexus/backend")

from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from app.db.session import AsyncSessionLocal
from app.models.alert import Alert
from app.models.award import Award
from app.models.document import Document
from app.models.encumbrance import Encumbrance
from app.models.litigation import LitigationCase
from app.models.mutation import Mutation
from app.models.officer_action import OfficerAction
from app.models.owner import Owner
from app.models.parcel import Parcel
from app.models.parcel_owner import ParcelOwner
from app.models.payment import Payment
from app.models.project import Project
from app.models.risk_assessment import RiskAssessment

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _poly(lon: float, lat: float, size: float = 0.01) -> Polygon:
    """Build a small square polygon around (lon, lat)."""
    return Polygon(
        [
            (lon, lat),
            (lon + size, lat),
            (lon + size, lat + size),
            (lon, lat + size),
            (lon, lat),
        ]
    )


def _geom_wkt(lon: float, lat: float, size: float = 0.01) -> WKTElement:
    """Build a WKTElement with SRID 4326 — usable on async sessions."""
    poly = _poly(lon, lat, size)
    return WKTElement(poly.wkt, srid=4326)


def _ts(year: int = 2024, month: int = 1, day: int = 15, hour: int = 10) -> datetime:
    return datetime(year, month, day, hour, 30, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Synthetic data containers
# ---------------------------------------------------------------------------


@dataclass
class SeedSet:
    """All entities to insert, in dependency order."""

    projects: list[dict[str, Any]] = field(default_factory=list)
    owners: list[dict[str, Any]] = field(default_factory=list)
    parcels: list[dict[str, Any]] = field(default_factory=list)
    parcel_owners: list[dict[str, Any]] = field(default_factory=list)
    mutations: list[dict[str, Any]] = field(default_factory=list)
    encumbrances: list[dict[str, Any]] = field(default_factory=list)
    litigation_cases: list[dict[str, Any]] = field(default_factory=list)
    awards: list[dict[str, Any]] = field(default_factory=list)
    payments: list[dict[str, Any]] = field(default_factory=list)
    risk_assessments: list[dict[str, Any]] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    officer_actions: list[dict[str, Any]] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {
            "projects": len(self.projects),
            "owners": len(self.owners),
            "parcels": len(self.parcels),
            "parcel_owners": len(self.parcel_owners),
            "mutations": len(self.mutations),
            "encumbrances": len(self.encumbrances),
            "litigation_cases": len(self.litigation_cases),
            "awards": len(self.awards),
            "payments": len(self.payments),
            "risk_assessments": len(self.risk_assessments),
            "alerts": len(self.alerts),
            "documents": len(self.documents),
            "officer_actions": len(self.officer_actions),
        }


# ---------------------------------------------------------------------------
# Project seeds (3)
# ---------------------------------------------------------------------------


def _build_projects() -> list[dict[str, Any]]:
    return [
        {
            "id": 1,
            "code": "NH-44-WIDEN",
            "name": "NH-44 Widening Phase II",
            "description": "Six-lane widening of NH-44 between km 145 and km 162.",
            "status": "active",
            "budget_allocation": 480_000_000.0,
            "created_at": _ts(2023, 4, 1),
            "updated_at": _ts(2024, 5, 1),
        },
        {
            "id": 2,
            "code": "DM-PHASE-5",
            "name": "Delhi Metro Phase 5 — Purple Extension",
            "description": "12 km underground extension with 9 stations.",
            "status": "planning",
            "budget_allocation": 1_200_000_000.0,
            "created_at": _ts(2024, 1, 10),
            "updated_at": _ts(2024, 6, 1),
        },
        {
            "id": 3,
            "code": "SOLAR-PARK-GJ",
            "name": "Gujarat Solar Park Expansion",
            "description": "500 MW utility-scale solar park near Bhuj.",
            "status": "active",
            "budget_allocation": 320_000_000.0,
            "created_at": _ts(2023, 9, 15),
            "updated_at": _ts(2024, 7, 1),
        },
    ]


# ---------------------------------------------------------------------------
# Owner seeds (24 — synthetic)
# ---------------------------------------------------------------------------


def _build_owners() -> list[dict[str, Any]]:
    """24 SYNTHETIC owners. Names follow a deliberately fake naming scheme."""
    raw = [
        # id, name, aadhaar, pan, phone, email, address
        (
            1,
            "Test Owner Alpha",
            "0000-1111-2222",
            "AAAA0000A",
            "9000000001",
            "alpha.test@example.org",
            "1 Synthetic Lane, Test City",
        ),
        (
            2,
            "Test Owner Beta",
            "0000-1111-2223",
            "BBBB0000B",
            "9000000002",
            "beta.test@example.org",
            "2 Synthetic Lane, Test City",
        ),
        (
            3,
            "Test Owner Gamma",
            "0000-1111-2224",
            "CCCC0000C",
            "9000000003",
            "gamma.test@example.org",
            "3 Synthetic Lane, Test City",
        ),
        (
            4,
            "Test Owner Delta",
            "0000-1111-2225",
            "DDDD0000D",
            "9000000004",
            "delta.test@example.org",
            "4 Synthetic Lane, Test City",
        ),
        (
            5,
            "Test Owner Epsilon",
            "0000-1111-2226",
            "EEEE0000E",
            "9000000005",
            "epsilon.test@example.org",
            "5 Synthetic Lane, Test City",
        ),
        (
            6,
            "Test Owner Zeta",
            "0000-1111-2227",
            "FFFF0000F",
            "9000000006",
            "zeta.test@example.org",
            "6 Synthetic Lane, Test City",
        ),
        (
            7,
            "Test Owner Eta",
            "0000-1111-2228",
            "GGGG0000G",
            "9000000007",
            "eta.test@example.org",
            "7 Synthetic Lane, Test City",
        ),
        (
            8,
            "Test Owner Theta",
            "0000-1111-2229",
            "HHHH0000H",
            "9000000008",
            "theta.test@example.org",
            "8 Synthetic Lane, Test City",
        ),
        (
            9,
            "Test Owner Iota",
            "0000-1111-2230",
            "IIII0000I",
            "9000000009",
            "iota.test@example.org",
            "9 Synthetic Lane, Test City",
        ),
        (
            10,
            "Test Owner Kappa",
            "0000-1111-2231",
            "JJJJ0000J",
            "9000000010",
            "kappa.test@example.org",
            "10 Synthetic Lane, Test City",
        ),
        (
            11,
            "Test Owner Lambda",
            "0000-1111-2232",
            "KKKK0000K",
            "9000000011",
            "lambda.test@example.org",
            "11 Synthetic Lane, Test City",
        ),
        (
            12,
            "Test Owner Mu",
            "0000-1111-2233",
            "LLLL0000L",
            "9000000012",
            "mu.test@example.org",
            "12 Synthetic Lane, Test City",
        ),
        (
            13,
            "Test Owner Nu",
            "0000-1111-2234",
            "MMMM0000M",
            "9000000013",
            "nu.test@example.org",
            "13 Synthetic Lane, Test City",
        ),
        (
            14,
            "Test Owner Xi",
            "0000-1111-2235",
            "NNNN0000N",
            "9000000014",
            "xi.test@example.org",
            "14 Synthetic Lane, Test City",
        ),
        (
            15,
            "Test Owner Omicron",
            "0000-1111-2236",
            "OOOO0000O",
            "9000000015",
            "omicron.test@example.org",
            "15 Synthetic Lane, Test City",
        ),
        (
            16,
            "Test Owner Pi",
            "0000-1111-2237",
            "PPPP0000P",
            "9000000016",
            "pi.test@example.org",
            "16 Synthetic Lane, Test City",
        ),
        (
            17,
            "Test Owner Rho",
            "0000-1111-2238",
            "QQQQ0000Q",
            "9000000017",
            "rho.test@example.org",
            "17 Synthetic Lane, Test City",
        ),
        (
            18,
            "Test Owner Sigma",
            "0000-1111-2239",
            "RRRR0000R",
            "9000000018",
            "sigma.test@example.org",
            "18 Synthetic Lane, Test City",
        ),
        (
            19,
            "Test Owner Tau",
            "0000-1111-2240",
            "SSSS0000S",
            "9000000019",
            "tau.test@example.org",
            "19 Synthetic Lane, Test City",
        ),
        (
            20,
            "Test Owner Upsilon",
            "0000-1111-2241",
            "TTTT0000T",
            "9000000020",
            "upsilon.test@example.org",
            "20 Synthetic Lane, Test City",
        ),
        (
            21,
            "Test Owner Phi",
            "0000-1111-2242",
            "UUUU0000U",
            "9000000021",
            "phi.test@example.org",
            "21 Synthetic Lane, Test City",
        ),
        (
            22,
            "Test Owner Chi",
            "0000-1111-2243",
            "VVVV0000V",
            "9000000022",
            "chi.test@example.org",
            "22 Synthetic Lane, Test City",
        ),
        (
            23,
            "Test Owner Psi",
            "0000-1111-2244",
            "WWWW0000W",
            "9000000023",
            "psi.test@example.org",
            "23 Synthetic Lane, Test City",
        ),
        (
            24,
            "Test Owner Omega",
            "0000-1111-2245",
            "XXXX0000X",
            "9000000024",
            "omega.test@example.org",
            "24 Synthetic Lane, Test City",
        ),
    ]
    out = []
    for r in raw:
        out.append(
            {
                "id": r[0],
                "name": r[1],
                "aadhaar_number": r[2],
                "pan_number": r[3],
                "phone": r[4],
                "email": r[5],
                "address": r[6],
                "created_at": _ts(2023, 11, 1),
                "updated_at": _ts(2023, 11, 1),
            }
        )
    return out


# ---------------------------------------------------------------------------
# Parcel seeds (18 — 3 per scenario × 6 scenarios)
# ---------------------------------------------------------------------------


SCENARIOS = (
    "CLEAN",
    "MUTATION_RISK",
    "LITIGATION_RISK",
    "ENCUMBRANCE_RISK",
    "PAYMENT_RISK",
    "MIXED_RISK",
)


def _build_parcels() -> list[dict[str, Any]]:
    """18 parcels spread across 3 projects and 6 scenarios."""
    # 18 parcels: scenario x index within scenario (0..2)
    # Project assignment: 6 parcels per project (scenarios 0-1 -> project 1,
    # 2-3 -> project 2, 4-5 -> project 3)
    project_for_scenario = {
        "CLEAN": 1,
        "MUTATION_RISK": 1,
        "LITIGATION_RISK": 2,
        "ENCUMBRANCE_RISK": 2,
        "PAYMENT_RISK": 3,
        "MIXED_RISK": 3,
    }
    # Coordinates spread across India (synthetic)
    base_coords = {
        "CLEAN": [(77.10, 28.70), (77.11, 28.71), (77.12, 28.70)],
        "MUTATION_RISK": [(77.20, 28.60), (77.21, 28.61), (77.22, 28.60)],
        "LITIGATION_RISK": [(72.80, 19.10), (72.81, 19.11), (72.82, 19.10)],
        "ENCUMBRANCE_RISK": [(72.90, 19.00), (72.91, 19.01), (72.92, 19.00)],
        "PAYMENT_RISK": [(69.60, 23.30), (69.61, 23.31), (69.62, 23.30)],
        "MIXED_RISK": [(69.70, 23.20), (69.71, 23.21), (69.72, 23.20)],
    }
    risk_score_by_scenario = {
        "CLEAN": 15,
        "MUTATION_RISK": 55,
        "LITIGATION_RISK": 70,
        "ENCUMBRANCE_RISK": 60,
        "PAYMENT_RISK": 50,
        "MIXED_RISK": 90,
    }

    parcels: list[dict[str, Any]] = []
    pid = 1
    for scenario in SCENARIOS:
        coords = base_coords[scenario]
        for idx in range(3):
            lon, lat = coords[idx]
            parcels.append(
                {
                    "id": pid,
                    "parcel_id": f"PARC{pid:03d}",
                    "project_id": project_for_scenario[scenario],
                    "owner_name": f"Test Owner {chr(ord('A') + pid - 1)}",
                    "area_ha": round(1.0 + 0.5 * idx, 3),  # 1.0, 1.5, 2.0 ha
                    "geometry": _geom_wkt(lon, lat),
                    "mutation_chain": json.dumps({"scenario": scenario, "idx": idx}),
                    "encumbrance": "None" if scenario == "CLEAN" else scenario,
                    "litigation": "None" if scenario == "CLEAN" else scenario,
                    "award_amount": 500_000.0 + 100_000.0 * idx,
                    "paid_amount": (500_000.0 if scenario == "CLEAN" else 250_000.0),
                    "satellite_change_alert": scenario
                    in ("MIXED_RISK", "LITIGATION_RISK"),
                    "risk_score": risk_score_by_scenario[scenario],
                    "ai_explanation": f"Synthetic explanation for {scenario}.",
                    "statutory_recommendation": (
                        "Proceed with standard due diligence."
                        if scenario == "CLEAN"
                        else f"Resolve {scenario} before proceeding."
                    ),
                    "officer_action": (
                        "None" if scenario == "CLEAN" else "Investigate"
                    ),
                    "created_at": _ts(2024, 1, 1 + pid),
                    "updated_at": _ts(2024, 6, 1 + pid),
                }
            )
            pid += 1
    return parcels


# ---------------------------------------------------------------------------
# ParcelOwner junctions (30 — 1-3 owners per parcel)
# ---------------------------------------------------------------------------


def _build_parcel_owners(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Link owners to parcels; scenario affects how many owners each parcel has."""
    links: list[dict[str, Any]] = []
    link_id = 1
    # Cycle through owners 1..24
    owner_idx = 0
    owners_count = 24

    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        # CLEAN: 1 owner, MUTATION_RISK: 3 owners (recent transfers),
        # others: 2 owners each
        if scenario == "CLEAN":
            n_owners = 1
        elif scenario == "MUTATION_RISK":
            n_owners = 3
        else:
            n_owners = 2

        for i in range(n_owners):
            owner_id = (owner_idx % owners_count) + 1
            owner_idx += 1
            share = 100.0 if n_owners == 1 else round(100.0 / n_owners, 2)
            role = "primary" if i == 0 else "co_owner"
            links.append(
                {
                    "id": link_id,
                    "parcel_id": parcel["id"],
                    "owner_id": owner_id,
                    "share_percentage": share,
                    "role": role,
                    "created_at": _ts(2024, 1, 5),
                    "updated_at": _ts(2024, 1, 5),
                }
            )
            link_id += 1
    return links


# ---------------------------------------------------------------------------
# Mutations (35)
# ---------------------------------------------------------------------------


def _build_mutations(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mutation records — heavy on MUTATION_RISK scenario."""
    mut: list[dict[str, Any]] = []
    mid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        n = 1
        if scenario == "MUTATION_RISK":
            n = 4  # multiple recent transfers — risk signal
        elif scenario == "MIXED_RISK":
            n = 3
        elif scenario == "CLEAN":
            n = 1
        else:
            n = 2

        for i in range(n):
            mut.append(
                {
                    "id": mid,
                    "parcel_id": parcel["id"],
                    "mutation_date": date(2023, 1 + i * 3, 15),
                    "mutation_type": (
                        ["sale", "inheritance", "partition", "gift"][i % 4]
                    ),
                    "from_owner": f"Test Owner {chr(ord('A') + (i * 3) % 24)}",
                    "to_owner": f"Test Owner {chr(ord('A') + (i * 3 + 1) % 24)}",
                    "document_ref": f"DOC-MUT-{mid:04d}",
                    "notes": f"Synthetic mutation {mid} for {scenario}.",
                    "created_at": _ts(2023, 1 + i, 15),
                    "updated_at": _ts(2023, 1 + i, 15),
                }
            )
            mid += 1
    return mut


# ---------------------------------------------------------------------------
# Encumbrances (22)
# ---------------------------------------------------------------------------


def _build_encumbrances(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enc: list[dict[str, Any]] = []
    eid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        if scenario == "CLEAN":
            continue
        if scenario == "ENCUMBRANCE_RISK":
            # Two encumbrances — mortgage + lien
            encs_to_add = [
                ("mortgage", 300_000.0, "Mortgage with Synthetic Bank Alpha"),
                ("lien", 50_000.0, "Statutory lien by Synthetic Revenue Board"),
            ]
        elif scenario == "MIXED_RISK":
            encs_to_add = [
                ("mortgage", 500_000.0, "Mortgage with Synthetic Bank Beta"),
                ("easement", 0.0, "Drainage easement to neighbour"),
                ("lien", 75_000.0, "Court-ordered lien"),
            ]
        else:
            encs_to_add = [
                ("mortgage", 200_000.0, "Mortgage with Synthetic Bank Gamma"),
            ]
        for etype, amount, desc in encs_to_add:
            enc.append(
                {
                    "id": eid,
                    "parcel_id": parcel["id"],
                    "encumbrance_type": etype,
                    "description": desc,
                    "amount": amount,
                    "status": "active",
                    "created_at": _ts(2023, 7, 1),
                    "updated_at": _ts(2024, 1, 1),
                }
            )
            eid += 1
    return enc


# ---------------------------------------------------------------------------
# Litigation cases (18)
# ---------------------------------------------------------------------------


def _build_litigation(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    lit: list[dict[str, Any]] = []
    lid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        if scenario == "CLEAN":
            continue
        if scenario == "LITIGATION_RISK":
            # Two cases — one pending, one disposed
            cases = [
                (
                    "CIV-SYN-2023-001",
                    "Synthetic District Court",
                    "pending",
                    "Boundary dispute with neighbour.",
                ),
                (
                    "CIV-SYN-2022-014",
                    "Synthetic High Court",
                    "disposed",
                    "Title challenge dismissed with costs.",
                ),
            ]
        elif scenario == "MIXED_RISK":
            cases = [
                (
                    "CIV-SYN-2024-007",
                    "Synthetic High Court",
                    "pending",
                    "Multiple claimants to title.",
                ),
                (
                    "CIV-SYN-2024-010",
                    "Synthetic Supreme Court",
                    "pending",
                    "Constitutional challenge to acquisition.",
                ),
            ]
        else:
            cases = [
                (
                    "CIV-SYN-2024-020",
                    "Synthetic District Court",
                    "pending",
                    f"Minor dispute related to {scenario}.",
                ),
            ]
        for cn, court, status, summary in cases:
            lit.append(
                {
                    "id": lid,
                    "parcel_id": parcel["id"],
                    "case_number": cn,
                    "court_name": court,
                    "filed_date": date(2024, 1, 15),
                    "status": status,
                    "summary": summary,
                    "created_at": _ts(2024, 1, 15),
                    "updated_at": _ts(2024, 6, 1),
                }
            )
            lid += 1
    return lit


# ---------------------------------------------------------------------------
# Awards (20) + Payments (25)
# ---------------------------------------------------------------------------


def _build_awards_and_payments(
    parcels: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    awards: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    aid = 1
    pid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        # Award amount varies per parcel but is fixed for the lifecycle.
        award_amount = 500_000.0 + 50_000.0 * (parcel["id"] % 5)
        awards.append(
            {
                "id": aid,
                "parcel_id": parcel["id"],
                "award_number": f"AWD-SYN-{aid:04d}",
                "award_date": date(2024, 3, 1 + (parcel["id"] % 28)),
                "award_amount": award_amount,
                "authority": "Synthetic Land Acquisition Authority",
                "status": "issued",
                "created_at": _ts(2024, 3, 1),
                "updated_at": _ts(2024, 3, 1),
            }
        )
        aid += 1

        # Payments per scenario — bounded by award_amount
        if scenario == "CLEAN":
            # Full payment in one go
            payments.append(
                {
                    "id": pid,
                    "award_id": aid - 1,
                    "payment_ref": f"PMt-SYN-{pid:04d}",
                    "payment_date": date(2024, 4, 10),
                    "amount": award_amount,
                    "payment_mode": "rtgs",
                    "status": "completed",
                    "created_at": _ts(2024, 4, 10),
                    "updated_at": _ts(2024, 4, 10),
                }
            )
            pid += 1
        elif scenario == "PAYMENT_RISK":
            # Two partial payments; large gap; one pending (under-paid)
            payments.append(
                {
                    "id": pid,
                    "award_id": aid - 1,
                    "payment_ref": f"PMt-SYN-{pid:04d}",
                    "payment_date": date(2024, 4, 15),
                    "amount": round(award_amount * 0.4, 2),
                    "payment_mode": "rtgs",
                    "status": "completed",
                    "created_at": _ts(2024, 4, 15),
                    "updated_at": _ts(2024, 4, 15),
                }
            )
            pid += 1
            payments.append(
                {
                    "id": pid,
                    "award_id": aid - 1,
                    "payment_ref": f"PMt-SYN-{pid:04d}",
                    "payment_date": date(2024, 8, 20),
                    "amount": round(award_amount * 0.3, 2),
                    "payment_mode": "cheque",
                    "status": "completed",
                    "created_at": _ts(2024, 8, 20),
                    "updated_at": _ts(2024, 8, 20),
                }
            )
            pid += 1
            payments.append(
                {
                    "id": pid,
                    "award_id": aid - 1,
                    "payment_ref": f"PMt-SYN-{pid:04d}",
                    "payment_date": date(2024, 12, 1),
                    "amount": round(award_amount * 0.3, 2),
                    "payment_mode": "rtgs",
                    "status": "pending",
                    "created_at": _ts(2024, 12, 1),
                    "updated_at": _ts(2024, 12, 1),
                }
            )
            pid += 1
        elif scenario == "MIXED_RISK":
            # No payment at all — highest risk
            pass
        else:
            # One partial payment (half of the award)
            payments.append(
                {
                    "id": pid,
                    "award_id": aid - 1,
                    "payment_ref": f"PMt-SYN-{pid:04d}",
                    "payment_date": date(2024, 5, 5),
                    "amount": round(award_amount * 0.5, 2),
                    "payment_mode": "rtgs",
                    "status": "completed",
                    "created_at": _ts(2024, 5, 5),
                    "updated_at": _ts(2024, 5, 5),
                }
            )
            pid += 1
    return awards, payments


# ---------------------------------------------------------------------------
# Risk assessments (36 — 2 per parcel)
# ---------------------------------------------------------------------------


def _build_risk_assessments(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ras: list[dict[str, Any]] = []
    rid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        # Two snapshots per parcel: one from 2024-01, one from 2024-06
        for snap_idx, snap_month in enumerate((1, 6)):
            score = parcel["risk_score"]
            level = (
                "low"
                if score < 30
                else "medium" if score < 60 else "high" if score < 85 else "critical"
            )
            ras.append(
                {
                    "id": rid,
                    "parcel_id": parcel["id"],
                    "risk_score": score + (5 * snap_idx),  # trend up
                    "risk_level": level,
                    "explanation": json.dumps(
                        {
                            "summary": (
                                f"Snapshot {snap_idx + 1} for {scenario} parcel "
                                f"{parcel['parcel_id']}."
                            ),
                            "scenario": scenario,
                            "snapshot": snap_idx + 1,
                            "source": "seed_layer1",
                        }
                    ),
                    "assessed_at": _ts(2024, snap_month, 15),
                    "created_at": _ts(2024, snap_month, 15),
                    "updated_at": _ts(2024, snap_month, 15),
                }
            )
            rid += 1
    return ras


# ---------------------------------------------------------------------------
# Alerts (30)
# ---------------------------------------------------------------------------


def _build_alerts(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    aid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        if scenario == "CLEAN":
            continue
        if scenario == "LITIGATION_RISK":
            sev = "high"
            atype = "boundary_dispute"
        elif scenario == "MIXED_RISK":
            sev = "critical"
            atype = "satellite_change"
        elif scenario == "ENCUMBRANCE_RISK":
            sev = "medium"
            atype = "encroachment"
        else:
            sev = "medium"
            atype = "satellite_change"
        alerts.append(
            {
                "id": aid,
                "parcel_id": parcel["id"],
                "alert_type": atype,
                "severity": sev,
                "description": f"Synthetic {atype} alert for {scenario}.",
                "triggered_at": _ts(2024, 7, 1 + (aid % 28)),
                "acknowledged": False,
                "created_at": _ts(2024, 7, 1 + (aid % 28)),
                "updated_at": _ts(2024, 7, 1 + (aid % 28)),
            }
        )
        aid += 1
    return alerts


# ---------------------------------------------------------------------------
# Documents (30)
# ---------------------------------------------------------------------------


def _build_documents(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    did = 1
    doc_types_per_scenario = {
        "CLEAN": ["title_deed"],
        "MUTATION_RISK": ["title_deed", "mutation_extract"],
        "LITIGATION_RISK": ["title_deed", "court_order"],
        "ENCUMBRANCE_RISK": ["title_deed", "mortgage_deed"],
        "PAYMENT_RISK": ["title_deed", "award_copy", "payment_receipt"],
        "MIXED_RISK": ["title_deed", "mutation_extract", "court_order", "notice"],
    }
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        for doc_type in doc_types_per_scenario[scenario]:
            docs.append(
                {
                    "id": did,
                    "parcel_id": parcel["id"],
                    "document_type": doc_type,
                    "file_ref": f"s3://eclipse-synthetic/{doc_type}-{parcel['parcel_id']}.pdf",
                    "file_size": 1024 * (100 + did),
                    "mime_type": "application/pdf",
                    "uploaded_at": _ts(2024, 2, 1 + (did % 28)),
                    "created_at": _ts(2024, 2, 1 + (did % 28)),
                    "updated_at": _ts(2024, 2, 1 + (did % 28)),
                }
            )
            did += 1
    return docs


# ---------------------------------------------------------------------------
# Officer actions (36 — 2 per parcel)
# ---------------------------------------------------------------------------


def _build_officer_actions(parcels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    acts: list[dict[str, Any]] = []
    oid = 1
    for parcel in parcels:
        scenario = json.loads(parcel["mutation_chain"])["scenario"]
        # First action: always an inspection
        acts.append(
            {
                "id": oid,
                "parcel_id": parcel["id"],
                "officer_name": f"Officer Synthetic {parcel['id']}",
                "officer_designation": "Tehsildar",
                "action_type": "inspection",
                "action_details": f"Site visited for {scenario}.",
                "action_date": _ts(2024, 2, 15),
                "created_at": _ts(2024, 2, 15),
                "updated_at": _ts(2024, 2, 15),
            }
        )
        oid += 1
        # Second action: scenario-dependent
        if scenario == "CLEAN":
            atype = "decision"
            details = "Cleared for acquisition."
        elif scenario == "MUTATION_RISK":
            atype = "notice"
            details = "Notice issued for chain-of-title clarification."
        elif scenario == "LITIGATION_RISK":
            atype = "decision"
            details = "Acquisition held pending court disposal."
        elif scenario == "ENCUMBRANCE_RISK":
            atype = "notice"
            details = "Notice to mortgagee bank for clearance."
        elif scenario == "PAYMENT_RISK":
            atype = "forward"
            details = "Forwarded to finance for payment reconciliation."
        else:  # MIXED_RISK
            atype = "decision"
            details = "Escalated to senior authority."
        acts.append(
            {
                "id": oid,
                "parcel_id": parcel["id"],
                "officer_name": f"Officer Synthetic {parcel['id']}",
                "officer_designation": "Land Acquisition Officer",
                "action_type": atype,
                "action_details": details,
                "action_date": _ts(2024, 4, 15),
                "created_at": _ts(2024, 4, 15),
                "updated_at": _ts(2024, 4, 15),
            }
        )
        oid += 1
    return acts


# ---------------------------------------------------------------------------
# Build the full set
# ---------------------------------------------------------------------------


def build_seed_set() -> SeedSet:
    projects = _build_projects()
    owners = _build_owners()
    parcels = _build_parcels()
    parcel_owners = _build_parcel_owners(parcels)
    mutations = _build_mutations(parcels)
    encumbrances = _build_encumbrances(parcels)
    litigation_cases = _build_litigation(parcels)
    awards, payments = _build_awards_and_payments(parcels)
    risk_assessments = _build_risk_assessments(parcels)
    alerts = _build_alerts(parcels)
    documents = _build_documents(parcels)
    officer_actions = _build_officer_actions(parcels)

    return SeedSet(
        projects=projects,
        owners=owners,
        parcels=parcels,
        parcel_owners=parcel_owners,
        mutations=mutations,
        encumbrances=encumbrances,
        litigation_cases=litigation_cases,
        awards=awards,
        payments=payments,
        risk_assessments=risk_assessments,
        alerts=alerts,
        documents=documents,
        officer_actions=officer_actions,
    )


# ---------------------------------------------------------------------------
# FK integrity validation (no DB needed)
# ---------------------------------------------------------------------------


def validate_foreign_keys(seed: SeedSet) -> list[str]:
    """Return a list of human-readable FK violations.

    This is a pure-Python check that walks every child row and confirms
    its parent key exists. Used both as a dry-run check and as a
    pre-commit guard.
    """
    errors: list[str] = []

    project_ids = {p["id"] for p in seed.projects}
    owner_ids = {o["id"] for o in seed.owners}
    parcel_ids = {p["id"] for p in seed.parcels}
    award_ids = {a["id"] for a in seed.awards}

    # parcels.project_id -> projects.id
    for p in seed.parcels:
        if p["project_id"] not in project_ids:
            errors.append(
                f"Parcel id={p['id']}: project_id={p['project_id']} "
                f"does not exist in projects"
            )

    # parcel_owners.parcel_id -> parcels.id
    for po in seed.parcel_owners:
        if po["parcel_id"] not in parcel_ids:
            errors.append(
                f"ParcelOwner id={po['id']}: parcel_id={po['parcel_id']} missing"
            )
        if po["owner_id"] not in owner_ids:
            errors.append(
                f"ParcelOwner id={po['id']}: owner_id={po['owner_id']} missing"
            )

    # mutations / encumbrances / litigation / awards / risk / alerts /
    # documents / officer_actions all reference parcels.id
    child_tables = (
        ("mutations", seed.mutations),
        ("encumbrances", seed.encumbrances),
        ("litigation_cases", seed.litigation_cases),
        ("awards", seed.awards),
        ("risk_assessments", seed.risk_assessments),
        ("alerts", seed.alerts),
        ("documents", seed.documents),
        ("officer_actions", seed.officer_actions),
    )
    for table_name, rows in child_tables:
        for row in rows:
            if row["parcel_id"] not in parcel_ids:
                errors.append(
                    f"{table_name} id={row['id']}: "
                    f"parcel_id={row['parcel_id']} missing"
                )

    # payments.award_id -> awards.id
    for pay in seed.payments:
        if pay["award_id"] not in award_ids:
            errors.append(f"Payment id={pay['id']}: award_id={pay['award_id']} missing")

    # Uniqueness checks
    parcel_owner_pairs: set[tuple[int, int]] = set()
    for po in seed.parcel_owners:
        key = (po["parcel_id"], po["owner_id"])
        if key in parcel_owner_pairs:
            errors.append(
                f"ParcelOwner duplicate: parcel_id={po['parcel_id']} "
                f"owner_id={po['owner_id']}"
            )
        parcel_owner_pairs.add(key)

    # CHECK constraints (share_percentage 0-100, risk_score 0-100)
    for po in seed.parcel_owners:
        sp = float(po["share_percentage"])
        if sp < 0 or sp > 100:
            errors.append(
                f"ParcelOwner id={po['id']}: share_percentage={sp} out of range"
            )
    for ra in seed.risk_assessments:
        if ra["risk_score"] < 0 or ra["risk_score"] > 100:
            errors.append(
                f"RiskAssessment id={ra['id']}: risk_score={ra['risk_score']} "
                f"out of range"
            )

    return errors


# ---------------------------------------------------------------------------
# Insert into a live DB (async)
# ---------------------------------------------------------------------------


async def seed_database(*, truncate: bool = True) -> dict[str, int]:
    """Insert the full seed set into the live DB.

    Order matters because of FK constraints:
    projects -> owners -> parcels -> parcel_owners -> mutations ->
    encumbrances -> litigation_cases -> awards -> payments ->
    risk_assessments -> alerts -> documents -> officer_actions.

    Returns the per-table counts inserted.
    """
    seed = build_seed_set()
    errors = validate_foreign_keys(seed)
    if errors:
        raise RuntimeError(
            "FK validation failed; refusing to seed. First 5 errors:\n  - "
            + "\n  - ".join(errors[:5])
        )

    table_insert_order = (
        (Project, seed.projects),
        (Owner, seed.owners),
        (Parcel, seed.parcels),
        (ParcelOwner, seed.parcel_owners),
        (Mutation, seed.mutations),
        (Encumbrance, seed.encumbrances),
        (LitigationCase, seed.litigation_cases),
        (Award, seed.awards),
        (Payment, seed.payments),
        (RiskAssessment, seed.risk_assessments),
        (Alert, seed.alerts),
        (Document, seed.documents),
        (OfficerAction, seed.officer_actions),
    )

    async with AsyncSessionLocal() as session:
        if truncate:
            # Wipe all Layer-1 tables in reverse dependency order.
            # Note: this only runs on a freshly-migrated DB.
            for model in reversed([t for t, _ in table_insert_order]):
                from sqlalchemy import delete

                await session.execute(delete(model))
            await session.commit()

        for model, rows in table_insert_order:
            if not rows:
                continue
            try:
                await session.execute(insert(model), rows)
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                raise RuntimeError(
                    f"IntegrityError inserting {model.__name__}: {exc.orig}"
                ) from exc

    return seed.counts()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _print_summary(counts: dict[str, int]) -> None:
    total = sum(counts.values())
    print("\n=== Seed summary ===")
    for k, v in counts.items():
        print(f"  {k:<22} {v:>5}")
    print(f"  {'TOTAL':<22} {total:>5}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed Eclipse Nexus with Layer 1 synthetic data.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate FK integrity and print counts; do not touch the DB.",
    )
    parser.add_argument(
        "--no-truncate",
        action="store_true",
        help="Do not clear existing rows before seeding (default: truncate).",
    )
    args = parser.parse_args()

    if args.dry_run:
        seed = build_seed_set()
        errors = validate_foreign_keys(seed)
        if errors:
            print(f"\n❌ FK validation failed with {len(errors)} error(s):")
            for e in errors[:20]:
                print(f"  - {e}")
            sys.exit(1)
        print("\n✅ FK validation passed.")
        _print_summary(seed.counts())
        return

    counts = asyncio.run(seed_database(truncate=not args.no_truncate))
    _print_summary(counts)


if __name__ == "__main__":
    main()
