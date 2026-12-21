# Twiggy Genie

AI-powered food-ordering platform built for the India AI Open Round 2 hackathon, comprising:

- **Twiggy Commerce API**: FastAPI + SQLAlchemy 2.x + PostgreSQL backend for restaurants, menus, carts, guardrails, and orders.
- **Twiggy MCP Server**: Remote Streamable HTTP MCP server using the official MCP Python SDK with bearer-token authentication.
- **Genie Web App**: Next.js + TypeScript + Tailwind CSS conversational ordering UI.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system design.

## Repository Structure

```
├── backend/        # FastAPI app, Commerce services, MCP server, Agent, tests
├── frontend/       # Next.js (App Router, TypeScript, Tailwind CSS)
├── data/           # Canonical dataset (restaurants, dishes, intents)
├── scripts/        # Dataset validation and utility scripts
├── docker-compose.yml
├── Makefile
├── .env.example
└── ARCHITECTURE.md
```

## Local Setup (macOS)

### Prerequisites

- Python 3.12+ with [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and `npm`
- Docker Desktop (for local PostgreSQL 16)

### 1. Environment

```bash
cp .env.example .env
```

### 2. Validate Dataset

```bash
make validate-data
```

### 3. Start Local PostgreSQL

```bash
make db-up
```

### 4. Backend Setup, Migrations, Seeding & Checks

```bash
make backend-sync
make db-migrate
make db-seed
make backend-test
make backend-lint
make backend-dev
```

The backend runs at `http://localhost:8000` (OpenAPI docs: `http://localhost:8000/docs`, health check: `GET /health`).

### 5. Example API Calls

Generate an isolated evaluation token:

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Search dishes and add to cart:

```bash
curl -s "http://localhost:8000/api/restaurants/search?city=Bengaluru&diet=veg&max_price=350"
curl -s -X POST http://localhost:8000/api/cart/items \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"dish_id":"D0001","quantity":1}'
```

### 6. Frontend Setup

```bash
cd frontend && npm install
make frontend-dev
```

The frontend runs at `http://localhost:3000`.
