# Eclipse Nexus — Setup

## 1. Configure environment
Copy `.env.example` to `.env` and add a valid Mapbox public token if you want the map to render.

## 2. Start services
```bash
docker compose up --build
```

## 3. Open
- Frontend: http://localhost:3000
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/health

## 4. Seed demo parcels
```bash
docker compose run --rm backend python -m seeds.seed_parcels
```

## Important
This is a hackathon MVP scaffold. Parcel records and GIS/AI integrations are demo/mock data unless connected to real government, GIS, OCR, RAG, and model services.
