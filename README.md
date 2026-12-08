# Eclipse Nexus

**Land acquisition intelligence and decision support · Hackathon MVP**

Eclipse Nexus explores how geospatial data, document processing and AI-assisted analysis can support land acquisition workflows. The project is a prototype, not a production government system or a validated decision-making tool.

## Project scope

| Domain | Approach |
| --- | --- |
| Geospatial analysis | PostgreSQL/PostGIS, Mapbox and Turf.js |
| Decision support | AI-assisted structured outputs |
| Parcel data | Development seed data and mock parcels |
| Document intelligence | Local PDF extraction and Tesseract OCR, with fixture-based fallback for development. Retrieval is represented by mock components. |

## Architecture

```mermaid
flowchart LR
    U[Browser] --> F[Next.js and Mapbox]
    F --> B[FastAPI backend]
    B --> P[PostgreSQL and PostGIS]
    B --> R[Redis]
    B --> A[AI integration]
    B --> M[MinIO and Qdrant services]
```

The diagram shows the development architecture. The repository includes local OCR and a mock fallback. AI-assisted analysis and retrieval remain prototype integrations.

## Technology stack

- **Frontend:** Next.js 14, React, TypeScript, Tailwind CSS, shadcn/ui, Mapbox GL JS
- **Backend:** FastAPI, Python 3.11, PostgreSQL + PostGIS, Redis (cache)
- **AI:** GLM (via API) – structured JSON outputs, RAG with Qdrant (mock)
- **GIS:** PostGIS, Turf.js (frontend), Mapbox
- **Storage:** MinIO‑compatible (mock)
- **Vector/RAG:** Qdrant (mock)
- **Documents:** PyMuPDF for PDFs, Tesseract for scanned pages and images, and a deterministic development fallback
- **Dev:** Docker, Poetry, npm/yarn, ESLint, Prettier, Ruff, Black


## Local development

Prerequisites: Docker with Docker Compose, Make, and Git.

```bash
git clone https://github.com/adarsh01-cyber/eclipse-nexus.git
cd eclipse-nexus
cp .env.example .env
# Configure local credentials and required tokens in .env
make dev
```

PowerShell users can copy the environment template with `Copy-Item .env.example .env`.

| Service | Local address |
| --- | --- |
| Frontend | http://localhost:3000 |
| API documentation | http://localhost:8000/docs |

Run `make seed` in a second terminal to load mock parcel data.

## Development commands

| Command | Purpose |
| --- | --- |
| `make dev` | Build and start the services |
| `make build` | Build Docker images |
| `make test` | Run configured backend and frontend tests |
| `make lint` | Run configured code quality checks |
| `make seed` | Populate mock parcel data |
| `make logs` | Follow service logs |

See [the architecture and implementation notes](docs) and [the backend test suite](backend/tests). Test and deployment results have not been independently verified. Keep local credentials and API tokens out of version control.

## Project status

Hackathon MVP. Mock data and integrations must be replaced and validated before real-world use. The system does not establish legal ownership, acquisition eligibility or compensation decisions.

## License

The original README identifies the intended license as MIT. A root LICENSE file was not found during the documentation review; confirm the licensing terms before redistribution.
