import asyncio
from datetime import datetime

from geoalchemy2.shape import from_shape
from shapely.geometry import Polygon
from sqlalchemy import insert

from app.db.session import AsyncSessionLocal
from app.models.parcel import Parcel

# Mock data: a few parcels around India
MOCK_PARCELS = [
    {
        "parcel_id": "PARC001",
        "owner_name": "Ramesh Kumar",
        "area_ha": 2.5,
        "geometry": Polygon(
            [
                [78.0, 27.0],
                [78.01, 27.0],
                [78.01, 27.01],
                [78.0, 27.01],
                [78.0, 27.0],
            ]
        ),
        "mutation_chain": '{"2020-01-01": "Transfer from A to B"}',
        "encumbrance": "None",
        "litigation": "None",
        "award_amount": 500000.0,
        "paid_amount": 450000.0,
        "satellite_change_alert": False,
        "risk_score": 20,
        "ai_explanation": "Low risk due to clear title and no litigation.",
        "statutory_recommendation": "Proceed with acquisition after standard due diligence.",
        "officer_action": "None",
        "created_at": datetime(2024, 1, 15),
        "updated_at": datetime(2024, 1, 15),
    },
    {
        "parcel_id": "PARC002",
        "owner_name": "Sunita Devi",
        "area_ha": 1.2,
        "geometry": Polygon(
            [
                [77.5, 28.5],
                [77.51, 28.5],
                [77.51, 28.51],
                [77.5, 28.51],
                [77.5, 28.5],
            ]
        ),
        "mutation_chain": '{"2019-05-10": "Inheritance", "2021-03-02": "Sale"}',
        "encumbrance": "Mortgage with Bank X",
        "litigation": "Pending dispute over boundary",
        "award_amount": 300000.0,
        "paid_amount": 200000.0,
        "satellite_change_alert": True,
        "risk_score": 75,
        "ai_explanation": "High risk due to pending litigation and satellite-detected change.",
        "statutory_recommendation": "Hold acquisition; resolve litigation and verify encumbrance.",
        "officer_action": "Request legal clearance",
        "created_at": datetime(2024, 2, 1),
        "updated_at": datetime(2024, 2, 1),
    },
]


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        for payload in MOCK_PARCELS:
            geom = from_shape(payload["geometry"], srid=4326)  # type: ignore[arg-type]
            payload["geometry"] = geom
            stmt = insert(Parcel).values(**payload)
            await session.execute(stmt)
        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed())
