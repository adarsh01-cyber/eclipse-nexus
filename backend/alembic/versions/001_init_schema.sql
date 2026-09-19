-- This file is used by Alembic to create the initial schema.
-- We keep the raw SQL for simplicity in the hackathon.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE parcels (
    id SERIAL PRIMARY KEY,
    parcel_id VARCHAR(50) UNIQUE NOT NULL,
    owner_name VARCHAR(200),
    area_ha NUMERIC(10,3),
    geometry GEOMETRY(POLYGON, 4326),
    mutation_chain TEXT,
    encumbrance VARCHAR(200),
    litigation VARCHAR(200),
    award_amount NUMERIC(12,2),
    paid_amount NUMERIC(12,2),
    satellite_change_alert BOOLEAN DEFAULT FALSE,
    risk_score INTEGER,
    ai_explanation TEXT,
    statutory_recommendation TEXT,
    officer_action VARCHAR(200),
    created_at DATE,
    updated_at DATE
);
