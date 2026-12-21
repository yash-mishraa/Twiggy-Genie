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

### 6. MCP Server & External Clients (`/mcp`)

The authenticated Streamable HTTP MCP server is mounted at `http://localhost:8000/mcp` using the official MCP Python SDK (`mcp==1.30.0`).

- **Authentication**: Every `/mcp` request requires `Authorization: Bearer <TOKEN>` (same token returned by `POST /api/eval/token`).
- **Required Tools (8)**:
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`

**MCP Inspector:**

```bash
npx @modelcontextprotocol/inspector
```
- Transport Type: `Streamable HTTP`
- URL: `http://localhost:8000/mcp`
- Header: `Authorization: Bearer <TOKEN>`

**Cursor / Claude Desktop (Streamable HTTP config):**

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <TOKEN>"
      }
    }
  }
}
```

**Confirmation Security**: `preview_order` computes a deterministic SHA-256 `cart_snapshot_hash` and persists a 5-minute single-use `confirmation_id` in PostgreSQL. Any cart or profile change invalidates outstanding confirmations, orders over ₹2,000 require `high_value_acknowledged=true`, and `place_order` consumes the confirmation atomically under `SELECT ... FOR UPDATE`.

### 7. Genie AI Agent, Local Dev & Frontend Architecture

- **Frontend (`frontend/src/`)**: Next.js App Router (`/`), `Plus Jakarta Sans` & `DM Sans` typography (tabular numerals for prices), Twiggy Genie brand tokens (`#FBF8F1` Oat Milk canvas, `#173D34` Deep Juniper primary, `#B9CF9A` Soft Sage, `#F5B585` Apricot), `prefers-reduced-motion` support, and responsive desktop/tablet/mobile drawer layouts.
- **Components**: `IntroSplash` (PrismaticBurst intro), `AuthGate` (3D `TiltedCard` with Quick Demo front & Sign In / Sign Up back), `Sidebar` (collapsible conversations + accessible `role="dialog"` dietary/address/memory settings), `ChatWorkspace` (streaming SSE, tool traces, retry, `OrderPreviewCard`, `Refresh Status`/`Cancel Order`), `RestaurantExplorer` (browse 120 restaurants, city/cuisine/open filters, dish menus), `DishCard`, and `CartPanel`.

Start PostgreSQL, run migrations/seed, and launch both backend (`:8000`) and frontend (`:3000`) with one command:

```bash
make dev
```

Or run the complete verification suite (`validate-data`, `pytest`, `ruff`, `mypy`, `vitest`, `eslint`, `tsc`, `next build`):

```bash
make test
```

Configure an OpenAI-compatible LLM provider in `.env`:

```bash
LLM_API_KEY=your_api_key
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=google/gemini-2.0-flash-001
LLM_TIMEOUT_SECONDS=45.0
```

Start the frontend:

```bash
cd frontend && npm install
npm test
npm run build
make frontend-dev
```

The frontend runs at `http://localhost:3000` (configured via `NEXT_PUBLIC_API_URL=http://localhost:8000`).

#### Streaming Chat API (`POST /api/agent/chat`)

Streams Server-Sent Events (`text/event-stream`):
`message_start`, `token`, `tool_call_start`, `tool_call_result`, `clarification_required`, `cart_updated`, `order_preview`, `order_placed`, `error`, `message_complete`.

Conversations are persisted in PostgreSQL (`conversations`, `conversation_messages`) and scoped per authenticated user via `GET/DELETE /api/agent/conversations`.

### 8. Evaluation Suite & CI

Run the 40-intent dataset evaluation (`data/intents.json`, deterministic or `--live` against the configured LLM) and the 120-scenario safety/reliability suite:

```bash
cd backend && uv run python -m app.evals.intents
cd backend && uv run python -m app.evals.intents --live --limit 25
cd backend && uv run python -m app.evals
```

#### Measured Evaluation Results

| Suite | Mode | Task Success | Constraint Violations | Avg Tool Calls | Avg Latency | Est. Cost |
|---|---|---|---|---|---|---|
| `data/intents.json` (40 intents) | Deterministic | 40 / 40 (100.0%) | 0 | 0.85 | 8.65 ms | \$0.00 |
| `data/intents.json` (25 intents) | Live (`google/gemini-2.5-flash-lite` via OpenRouter) | 25 / 25 (100.0%) | 0 | 1.00 | 3,048.10 ms | ~\$0.0061 |
| `data/hinglish_intents.json` (20 intents) | Deterministic | 20 / 20 (100.0%) | 0 | — | — | \$0.00 |
| `data/hinglish_intents.json` (12 intents) | Live (`google/gemini-2.5-flash-lite` via OpenRouter) | 11 / 12 (91.7%) | 0 | 0.83 | 3,003.88 ms | ~\$0.0029 |
| `app.evals` (120 scenarios) | Deterministic (`MockProvider`) | 120 / 120 (100.0%) | 0 | — | — | \$0.00 |

### 9. Core & Bonus Features

#### 9.1 Core Customer Features (Preference Memory, Live Order SSE & Addresses)

- **Preference Memory (G2)**: `user_preference_memories` stores recency-decayed (`0.8`) cuisine, dish, restaurant, and spice scores plus average spend and user-confirmed likes/dislikes (`GET/PATCH/DELETE /api/me/preferences`). Memory is strictly soft context for Genie and never overrides `UserProfile` diet, allergen, or budget guardrails.
- **Simulated Live Order Updates (G3)**: A background simulator loop in FastAPI `lifespan` advances eligible orders every 30s (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) using `SELECT ... FOR UPDATE SKIP LOCKED` and pushes per-user `order_status` SSE frames over `GET /api/orders/stream` (with `orders_snapshot` recovery on reconnect). *Note: This is an in-app simulated delivery lifecycle, not a live external courier integration.*
- **Address Management**: Users can add, edit, set default, and delete delivery addresses (`GET/POST /api/me/addresses`, `PUT/DELETE /api/me/addresses/{id}`, `POST /api/me/addresses/{id}/default`) from the Sidebar modal and pick a delivery address in `CartPanel`. Deletion is blocked (`409`) while referenced by an active order; users without saved addresses clearly see the deterministic city-center fallback notice.

#### 9.2 Bonus Capabilities (Voice, Hinglish, Group Ordering & Time/Weather Context)

- **Voice Input & Output (`ChatWorkspace.tsx`)**: Uses browser-native Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`, `en-IN`) to transcribe speech into the reviewable composer textarea (never auto-placing orders) and optional `speechSynthesis` (`Voice Replies` toggle + `Stop Speaking`), with graceful fallback for unsupported browsers or denied microphone permissions.
- **Hinglish Conversation Support (`prompts.py`, `data/hinglish_intents.json`)**: Understands Romanized Hindi, Devanagari, and English/Hinglish code-switching (`"kuch spicy suggest karo under 300"`, `"bina pyaaz lehsun"`, `"mera order kahan tak pahucha"`) under the exact same server-side guardrails. Run `uv run python -m app.evals.intents --dataset hinglish [--live]`.
- **Group Ordering (`/api/groups`, `GroupOrderPanel.tsx`, agent group tools)**: Authenticated hosts create an `OPEN` group with an unguessable 12-char `join_code` (`2h` expiry); participants join, add/remove only their own items (with individual dietary/allergen checks), view informational per-person splits, and the host atomically locks (`LOCKED`) and checks out one host-funded `Order` (`ORDERED`) via the single-use `OrderConfirmation` flow.
- **Time & Weather Context (`context_service.py`)**: Resolves the selected city's IANA timezone (`Asia/Kolkata`) into meal periods (`morning`, `afternoon`, `evening`, `night`, `late night`) and optionally fetches cached Open-Meteo weather when `WEATHER_PROVIDER_ENABLED=true` (failing open with `None` when disabled/unavailable).

GitHub Actions CI (`.github/workflows/ci.yml`) runs:
- **Backend**: `validate_dataset.py`, Alembic migrations, `seed_db.py`, `pytest` (including all 120 eval scenarios), `ruff`, `mypy --strict`, and `python -m app.evals`.
- **Frontend**: `npm test` (Vitest), `npm run lint` (ESLint), `npx tsc --noEmit`, and `npm run build`.

### 10. Production Operations & Deployment Readiness

See [docs/OPERATIONS.md](docs/OPERATIONS.md) for the complete production configuration reference, database pooling, backup/restore, Docker builds (`backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.prod.yml`), `/health` & `/ready` probes, LLM smoke test (`uv run python -m app.agent.smoke`), and rate-limiting constraints.

### 11. Brand Identity & Design System

The Twiggy Genie brand kit (`twiggy-genie-brand-kit/`) is integrated into the Next.js frontend:
- **Assets**: `frontend/public/brand/` (`logos/`, `assistant/`, `icons/`, `illustrations/`, `decor/`, `social/`, `app/`), plus App Router icons (`favicon.ico`, `icon.svg`, `apple-icon.png`) and `frontend/src/app/manifest.ts`.
- **Tokens & Fonts**: `frontend/src/app/tokens.css` (Deep Juniper `#173D34`, Soft Sage `#B9CF9A`, Apricot `#F5B585`, Garden Leaf `#597854`, Oat Milk `#FBF8F1`, Parchment `#F1EDE2`), `Plus Jakarta Sans` (display/headings/buttons) and `DM Sans` (body/chat/menus, tabular prices) via `next/font/google`.
- **UI Icons & States**: `BrandIcon` (`frontend/src/components/BrandIcon.tsx`) and `assistant/` + `illustrations/` states across auth, chat, explorer, cart, preview, and order placement.

### 12. Integration Hardening & Operational Notes

- **Group Ordering Agent Tools**: Supports `create_group_order`, `join_group_order`, `view_group_order`, `add_to_group_order`, `remove_from_group_order`, `leave_group_order`, and `lock_group_order` with `SELECT ... FOR UPDATE` concurrency locking, idempotent joins, join-code expiry (`GROUP_EXPIRED`), and single-checkout guards.
- **Voice & Context Hardening**: Browser `SpeechRecognition` / `speechSynthesis` handles tab `visibilitychange`, unmount cleanup, duplicate recognition guards, and cancellation without spurious error banners. Optional Open-Meteo weather context (`WEATHER_PROVIDER_ENABLED`) caches per rounded coordinates and degrades gracefully on timeouts or malformed payloads.
- **Evaluation & Test Results**:
  - `make test`: `validate_dataset.py` (120 restaurants, 3,000 dishes, 40 intents), `pytest` (65 passed), `ruff`, `mypy` (82 source files), `vitest` (14 passed), `eslint`, `tsc`, and `next build` all pass.
  - Deterministic evals: `app.evals` 120/120 (`100.00%`), `app.evals.intents` 40/40 (`100.00%`, 0 violations), `app.evals.intents --dataset hinglish` 20/20 (`100.00%`, 0 violations).
  - Live LLM Hinglish sample (`--dataset hinglish --live --limit 5`): 5/5 passed (`0` constraint violations, `3.53s` avg latency, `\$0.0013` estimated cost).
- **Known Operational Boundaries**:
  - `OrderEventBus` (`backend/app/services/order_events.py`) is an in-process per-user pub/sub (`Queue(maxsize=50)`), suited for single-worker deployments; multi-worker deployments require Redis pub/sub or similar external broker, while `GET /api/orders/{id}` and manual refresh recover state across reconnects.
  - Voice I/O relies on browser-native Web Speech APIs (`SpeechRecognition` / `speechSynthesis`), which require a Chromium/Safari-compatible browser and microphone permission.
