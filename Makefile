.PHONY: dev build test lint seed logs down

dev:
	docker compose up --build

build:
	docker compose build

test:
	docker compose run --rm backend pytest
	docker compose run --rm frontend npm test

lint:
	docker compose run --rm backend ruff check .
	docker compose run --rm backend black --check .
	docker compose run --rm frontend npm run lint

seed:
	docker compose run --rm backend python -m seeds.seed_parcels

logs:
	docker compose logs -f

down:
	docker compose down -v
