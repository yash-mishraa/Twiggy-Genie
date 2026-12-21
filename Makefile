.PHONY: dev test db-up db-down db-migrate db-seed validate-data backend-sync backend-dev backend-test backend-lint frontend-dev frontend-build

dev: db-up db-migrate db-seed
	@echo "Starting Twiggy Genie backend (8000) and frontend (3000)..."
	@trap 'kill 0' EXIT INT TERM; \
	(cd backend && uv run uvicorn app.main:app --reload --port 8000) & \
	(cd frontend && npm run dev -- --port 3000) & \
	wait

test: validate-data backend-test backend-lint
	cd frontend && npm test && npm run lint && npx next typegen && npx tsc --noEmit && npm run build

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

db-migrate:
	cd backend && uv run alembic upgrade head

db-seed:
	cd backend && uv run python ../scripts/seed_db.py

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
