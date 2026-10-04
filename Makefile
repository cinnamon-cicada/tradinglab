.PHONY: setup services api api-fixtures web worker test lint e2e fixtures openapi

setup:            ## Install Python and web dependencies
	uv sync
	cd apps/web && npm install

services:         ## Start PostgreSQL and Redis
	docker compose up -d

api:              ## API against the database
	uv run uvicorn tradinglab_api.main:app_factory --factory --reload --port 8000

api-fixtures:     ## API against the recorded prototype data set (no services needed)
	TL_DATA_MODE=fixtures uv run uvicorn tradinglab_api.main:app_factory --factory --reload --port 8000

web:
	cd apps/web && npm run dev

lint:
	uv run ruff check . && uv run ruff format --check .
	cd apps/web && npm run lint && npm run typecheck

test:
	uv run pytest

e2e:
	cd apps/web && npm run test:e2e

fixtures:         ## Regenerate the prototype data set
	uv run python scripts/build_prototype_fixtures.py

openapi:          ## Re-export the API contract and regenerate web client types
	uv run python scripts/export_openapi.py
	cd apps/web && npm run gen:api
