# Eclipse Nexus

National Land Acquisition Intelligence & Decision System – Hackathon MVP.

## Tech Stack
- **Frontend:** Next.js 14, React, TypeScript, Tailwind CSS, shadcn/ui, Mapbox GL JS
- **Backend:** FastAPI, Python 3.11, PostgreSQL + PostGIS, Redis (cache)
- **AI:** GLM (via API) – structured JSON outputs, RAG with Qdrant (mock)
- **GIS:** PostGIS, Turf.js (frontend), Mapbox
- **Storage:** MinIO‑compatible (mock)
- **Vector/RAG:** Qdrant (mock)
- **Docs:** PaddleOCR/Tesseract (mock)
- **Dev:** Docker, Poetry, npm/yarn, ESLint, Prettier, Ruff, Black

## Getting Started
1. Copy `.env.example` to `.env` and fill in secrets.
2. Run `make dev` to start all services.
3. Frontend: http://localhost:3000
4. Backend API docs: http://localhost:8000/docs
5. Run `make seed` to load mock parcel data.

## Development
- `make lint` – run ESLint + Prettier + Ruff
- `make test` – run Jest (frontend) and pytest (backend)
- `make build` – build Docker images

## License
MIT
