.PHONY: db-up db-down validate-data backend-sync backend-dev backend-test backend-lint frontend-dev frontend-build

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

validate-data:
	python3 scripts/validate_dataset.py

backend-sync:
	cd backend && uv sync --python 3.12

backend-dev:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

backend-test:
	cd backend && uv run pytest

backend-lint:
	cd backend && uv run ruff check . && uv run mypy app tests

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build
