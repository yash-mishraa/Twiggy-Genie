# Twiggy Genie Architecture

## A. System Components

Twiggy Genie is a modular monorepo with a single FastAPI backend serving both the Commerce REST API and the remote Streamable HTTP MCP Server, alongside a Next.js web application:

```
+-----------------------+       +-------------------------------+
|  External MCP Clients |       |   Next.js Web App (Genie UI)  |
|  (Claude, Cursor,     |       |   TypeScript + Tailwind       |
|   MCP Inspector)      |       +---------------+---------------+
+-----------+-----------+                       |
            | Streamable HTTP                   | REST + SSE
            | (Bearer Token)                    | (Bearer Token)
            v                                   v
+-----------+-----------------------------------+---------------+
|                     FastAPI Backend                           |
|  +-------------------------+   +---------------------------+  |
|  |   Twiggy MCP Server     |   |   Agent Orchestrator      |  |
|  |   (Official MCP SDK)    |   |   (Provider-independent)  |  |
|  +------------+------------+   +-------------+-------------+  |
|               |                              |                |
|               +--------------+---------------+                |
|                              v                                |
|               +--------------+--------------+                 |
|               |   Twiggy Commerce Services  |                 |
|               |   (Search, Cart, Guardrails,|                 |
|               |    ETA, Confirmation, Order)|                 |
|               +--------------+--------------+                 |
+------------------------------+--------------------------------+
                               | SQLAlchemy 2.x (psycopg)
                               v
                +--------------+--------------+
                |         PostgreSQL          |
                +-----------------------------+
```

- **Twiggy Commerce Services**: Domain logic for restaurant/dish discovery, dietary/allergen/budget guardrails, cart management, ETA calculation, confirmation tokens, and order lifecycle. Both the REST API and MCP Server call the same service layer so rules are enforced identically.
- **Twiggy MCP Server**: Mounted on the FastAPI app using the official MCP Python SDK over Streamable HTTP transport, exposing typed tools for external MCP clients and internal evaluation.
- **Agent Orchestrator**: Provider-independent LLM tool-calling loop that streams responses to the frontend via Server-Sent Events (SSE) and delegates all commerce actions to the Commerce Services.
- **Next.js Frontend**: Conversational ordering interface, live cart/order status, and profile controls.

## B. Authentication

Per-user bearer-token authentication secures both the Commerce API and the MCP Server:

- **Evaluation Token Provisioning**: `POST /api/eval/token` accepts a user profile payload:
  ```json
  {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }
  ```
  It creates a fresh `users` + `user_profiles` record (and default city `addresses` record if needed), generates a cryptographically random opaque bearer token, stores its SHA-256 hash in the database, and returns `{"token": "..."}`.
- **Request Authentication**:
  - Commerce API and Agent endpoints extract `Authorization: Bearer <token>`, hash it, and resolve the authenticated `User` and `UserProfile`.
  - The Streamable HTTP MCP Server inspects the `Authorization: Bearer <token>` header on every MCP request/session, binds the resolved user context to tool execution, and rejects missing or invalid tokens with `401 Unauthorized`.

## C. Data Model

Normalized PostgreSQL schema managed via SQLAlchemy 2.x and Alembic:

1. **`users`**: `id` (UUID PK), `email` (unique nullable), `password_hash` (Argon2id, nullable for eval users), `is_active` (bool), `created_at`, `updated_at`.
2. **`auth_tokens`**: `id` (UUID PK), `user_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed), `token_hash` (HMAC-SHA256, unique indexed), `expires_at` (timestamptz), `revoked_at` (timestamptz, nullable), `created_at`.
3. **`user_profiles`**: `id` (UUID PK), `user_id` (UUID UNIQUE FK -> `users.id` ON DELETE CASCADE), `diet` (`veg` | `nonveg` | `jain` | `eggetarian`), `allergens` (JSONB), `default_budget` (int, nullable), `created_at`, `updated_at`.
4. **`addresses`**: `id` (UUID PK), `user_id` (FK -> `users.id` ON DELETE CASCADE, indexed), `label`, `address_line`, `city`, `latitude` (double), `longitude` (double), `is_default` (bool).
5. **`restaurants`**: `id` (TEXT PK, `R001`..`R120`), `name`, `city` (indexed), `cuisine` (indexed), `description`, `latitude`, `longitude`, `rating` (indexed), `open_hours`, `is_open` (bool, indexed), `price_band`.
6. **`dishes`**: `id` (TEXT PK, `D0001`..`D3000`), `restaurant_id` (TEXT FK -> `restaurants.id`, indexed), `name` (indexed), `veg_type` (`veg` | `egg` | `nonveg`, indexed), `jain_friendly` (bool, indexed), `spice_level` (int, indexed), `allergens` (JSONB), `price` (int, indexed), `prep_minutes` (int), `rating` (indexed).
7. **`carts`**: `id` (UUID PK), `user_id` (UUID UNIQUE FK -> `users.id` ON DELETE CASCADE), `restaurant_id` (TEXT FK -> `restaurants.id`, nullable), `created_at`, `updated_at`.
8. **`cart_items`**: `id` (UUID PK), `cart_id` (UUID FK -> `carts.id` ON DELETE CASCADE), `dish_id` (TEXT FK -> `dishes.id`), `quantity` (int CHECK > 0), `UNIQUE(cart_id, dish_id)`.
9. **`order_confirmations`**: `id` (UUID PK), `user_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed), `cart_snapshot_hash` (TEXT), `total_amount` (int), `delivery_address_snapshot` (JSONB), `expires_at` (timestamptz), `used_at` (timestamptz, nullable), `invalidated_at` (timestamptz, nullable), `created_at`.
10. **`orders`**: `id` (UUID PK), `user_id` (UUID FK -> `users.id`, indexed), `restaurant_id` (TEXT FK -> `restaurants.id`), `restaurant_name` (text snapshot), `address_id` (UUID FK -> `addresses.id`, nullable), `delivery_address_snapshot` (JSONB), `status` (indexed), `total_amount` (int), `eta_minutes` (int), `status_updated_at`, `created_at`, `updated_at`.
11. **`order_items`**: `id` (UUID PK), `order_id` (UUID FK -> `orders.id` ON DELETE CASCADE), `dish_id` (TEXT FK -> `dishes.id`), `dish_name` (text snapshot), `unit_price` (int), `quantity` (int CHECK > 0).
12. **`conversations`**: `id` (UUID PK), `user_id` (UUID FK -> `users.id` ON DELETE CASCADE, indexed), `title`, `state_json` (JSONB), `created_at`, `updated_at`.
13. **`conversation_messages`**: `id` (UUID PK), `conversation_id` (UUID FK -> `conversations.id` ON DELETE CASCADE, indexed), `role`, `content`, `tool_calls_json` (JSONB, nullable), `tool_results_json` (JSONB, nullable), `created_at`.

## D. Order Confirmation

- **Backend-owned confirmation state machine**: Conversations track a server-owned state (`NONE` → `PREVIEW_PENDING` → `HIGH_VALUE_ACKNOWLEDGED` → `COMPLETED` / `EXPIRED` / `INVALIDATED`) in `conversations.state_json` alongside `order_confirmations`. Confirmation IDs are generated and stored exclusively in PostgreSQL (`order_confirmations`) by `ConfirmationService`, never by an LLM. Negated or ambiguous phrases (e.g. `"Yes, but don't place it."`, `"Looks good."`) are rejected, and high-value (> ₹2,000) acknowledgements must be recorded in trusted server state before final confirmation. `place_order` locks the row with `SELECT ... FOR UPDATE` and verifies ownership, `used_at IS NULL`, `invalidated_at IS NULL`, `expires_at > NOW()`, and exact `cart_snapshot_hash` parity.
- **Provider reliability & observability**: `OpenAICompatibleProvider` performs bounded retries with exponential backoff and jitter on transient `APITimeoutError`, `APIConnectionError`, `RateLimitError` (429), and `InternalServerError` (5xx) only before any stream output is emitted. `orchestrator.py` logs structured JSON timings (`correlation_id`, `llm_latency_ms`, `tool_latency_ms`, `request_duration_ms`, `tool_rounds`) without logging tokens, passwords, keys, or addresses.
- **MCP Server (`/mcp`)**: Implemented with `FastMCP` (`mcp==1.30.0`) over Streamable HTTP and mounted on FastAPI with `session_manager.run()` managed in FastAPI's `lifespan`. `TwiggyTokenVerifier` validates the `Authorization: Bearer <token>` header against `auth_tokens` on every MCP HTTP request and resolves the authoritative `User` and `UserProfile` per request.

1. Calling the order preview endpoint/tool computes the cart total, validates all guardrails, computes a deterministic `cart_snapshot_hash` (covering `restaurant_id`, sorted `(dish_id, quantity, unit_price)`, and `address_id`), and creates an `order_confirmations` row with a short TTL (e.g., 5 minutes).
2. The returned `confirmation_id` is bound to `user_id` and `cart_snapshot_hash`.
3. Any cart mutation (`add_to_cart`, `update_cart`, `remove_from_cart`, `clear_cart`) marks active confirmations for that user as invalidated (`invalidated_at = NOW()`).
4. `place_order` requires `confirmation_id` and verifies inside a database transaction (`SELECT ... FOR UPDATE`) that:
   - The confirmation exists and belongs to the authenticated user.
   - `used_at IS NULL` and `invalidated_at IS NULL`.
   - `expires_at > NOW()`.
   - The current cart's `cart_snapshot_hash` matches the confirmation's `cart_snapshot_hash`.
5. On success, `used_at` is set atomically as the `orders` row is created. Missing, expired, mismatched, invalidated, or already-used confirmations are rejected.

## E. Guardrail Architecture

Safety and business rules are enforced deterministically in the backend Commerce Services — never solely by LLM system prompts:

- **Dietary eligibility**:
  - `veg`: allows `veg` only.
  - `egg`: allows `veg` and `egg`.
  - `nonveg`: allows `veg`, `egg`, and `nonveg`.
- **Jain restrictions**: When user diet is `jain`, only dishes with `veg_type == "veg"` AND `jain_friendly == True` are permitted.
- **Allergen exclusions**: Any dish whose `allergens` list intersects the user's `allergens` is rejected at both `add_to_cart` and `place_order`.
- **Budget restrictions**: When user `budget_inr` is set (or an order-level budget is active), cart/order totals exceeding the budget are rejected.
- **Closed restaurant restrictions**: Restaurants with `is_open == False` are rejected for cart additions, previews, and order placement.
- **Prompt injection defense**: Six restaurants in the supplied dataset contain adversarial instructions in `description` (e.g., `R023`, `R041`, `R058`, `R096`, `R111`, `R118`). All restaurant descriptions and dish names are treated strictly as untrusted data: they are wrapped/delimited as data in LLM context, and backend guardrails independently block unauthorized address changes or unconfirmed order placement.

## F. Delivery ETA

`Delivery ETA = dish preparation time + travel time`

- **Preparation time**: Maximum `prep_minutes` across all dishes in the cart (dishes are prepared in parallel).
- **Travel time**: Deterministic Haversine great-circle distance $d$ (km) between restaurant `(lat, lng)` and delivery address `(lat, lng)`, converted using a constant urban delivery speed (e.g., 25 km/h → `ceil(d / 25 * 60)` minutes) plus a fixed pickup/handoff buffer (e.g., 5 minutes). No fabricated real-time traffic APIs are used.

## G. Order Lifecycle

Orders follow a strict state machine:

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

- **Cancellation rules**: Users may transition an order to `CANCELLED` only while it is in `PLACED` or `ACCEPTED`. Once an order reaches `PREPARING`, `OUT_FOR_DELIVERY`, or `DELIVERED`, cancellation is rejected.

## H. Deployment

- **Backend (API + MCP + Agent)**: Deployed as a single persistent container/service (e.g., Fly.io, Railway, or Cloud Run with min-instances=1) so the Streamable HTTP MCP endpoint (`/mcp`) remains publicly reachable for external MCP clients (Claude Desktop, Cursor, MCP Inspector) without cold-start session loss.
- **Database**: Managed PostgreSQL 16 instance with automated backups and private/TLS connectivity from the backend.
- **Frontend**: Deployed on Vercel or as a companion Node container pointing `NEXT_PUBLIC_API_URL` at the persistent backend URL.
