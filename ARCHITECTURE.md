# ARCHITECTURE.md — Twiggy Genie System Architecture

> Status: **Stage 5.2 complete.** Full backend Commerce API (migrations `d69fd66fdbaf` → `f3e8b3e21170` → `4b5880accf1a` → `46c48b21d338`), dataset ingestion, dietary/allergen service, auth/profiles/eval token, restaurant/menu/cart/order/tracking/cancellation APIs, and authenticated Streamable HTTP MCP server (`mcp==2.4.1`, `/mcp`, diagnostic `ping` + all 8 commerce tools) are implemented. Gemini agent orchestration, frontend, AI evaluations, and deployment remain planned.

## 1. High-Level System Architecture

Twiggy Genie follows a **modular monolithic backend** architecture. Both the REST Commerce API and the MCP server live inside the same backend deployment and delegate to a single shared business service layer backed by PostgreSQL (Supabase).

```mermaid
flowchart TB
    User["User (Web Browser)"]
    EvalHarness["External Eval Harness / Real MCP Client"]

    subgraph Frontend["Frontend (Vercel — Next.js, React, TS, Tailwind)"]
        UI["Chat & Commerce UI"]
    end

    subgraph Backend["Backend (Render — Python, FastAPI, Pydantic)"]
        AuthRoutes["Auth & Eval Token Routes"]
        CommerceRoutes["Commerce REST Routes"]
        AgentRoute["Agent Chat Orchestration"]
        MCPClient["Genuine MCP Client (in Agent)"]
        MCPServer["MCP Server (Streamable HTTP + Auth)"]

        subgraph Core["Shared Business Layer"]
            Services["Commerce, Cart, Order, ETA & Lifecycle Services"]
            Guardrails["Deterministic Guardrail Engine"]
        end

        Models["Database Models & Repositories"]
    end

    DB["PostgreSQL (Supabase)"]
    Gemini["Gemini API"]

    User --> UI
    UI -->|HTTPS REST + JWT| AuthRoutes
    UI -->|HTTPS REST + JWT| CommerceRoutes
    UI -->|HTTPS Chat + JWT| AgentRoute

    AgentRoute -->|Tool Selection / Reasoning| Gemini
    AgentRoute --> MCPClient
    MCPClient -->|Streamable HTTP + Bearer Token| MCPServer
    EvalHarness -->|Streamable HTTP + Eval Bearer Token| MCPServer

    CommerceRoutes --> Services
    MCPServer --> Services
    Services --> Guardrails
    Services --> Models
    Models --> DB
```

### Backend Module Separation
Inside `backend/`, keep responsibilities strictly separated:
- **API routes:** HTTP request/response handling, auth dependency wiring, status codes, no business logic.
- **Business services:** Discovery, filtering, ETA calculation, cart mutation, order preview/placement, lifecycle transitions, simulator, confirmation validation, and guardrail enforcement.
- **Database models:** Relational tables, constraints, indexes, and persistence queries.
- **Schemas:** Pydantic DTOs for REST API, eval token endpoint, internal service contracts, and typed MCP tool inputs/outputs.
- **Agent orchestration:** Gemini API loop, multi-turn context management, prompt-injection-resistant message framing, visible tool-call trace formatting, and genuine MCP client invocation.
- **MCP tools:** Thin authenticated wrappers exposing the 8 typed MCP tools via the official Python MCP SDK and delegating directly to the shared business services.

## 2. Frontend / Backend Communication

- **No duplicated business logic:** The Next.js frontend is a thin presentation layer. It does not calculate ETAs, validate budgets/allergens, manage order lifecycle transitions, or generate confirmation IDs.
- **Direct Commerce REST calls:** Used for signup/login, profile preferences, browsing restaurants/menus, viewing order tracking history, and triggering the order-status simulator.
- **Agent-driven operations:** User chat messages go to the backend agent endpoint (authenticated with the user's JWT). The agent orchestrates Gemini and invokes the **genuine MCP server** using an MCP client with the caller's bearer token, returning both natural-language responses and structured MCP tool-call traces so tool calls are visibly rendered in the UI.
- **Streaming / Transport:** Standard HTTPS JSON/SSE as appropriate for chat responses and tool-call visibility; MCP traffic uses Streamable HTTP.

## 3. MCP Architecture

- **SDK:** Official Python MCP SDK (`mcp==2.4.1`, `MCPServer` API — pinned in `backend/requirements.txt`).
- **Module layout (`backend/app/mcp/`):** `server.py` (server config + temporary `ping` tool), `transport.py` (Streamable HTTP ASGI app mounted last at `/` so exact `POST /mcp` has no 307 redirect), `auth.py` (`JwtTokenVerifier` reusing `app.core.security.decode_access_token` + short-lived DB active-user lookup), `context.py` (`ContextVar`-backed `get_authenticated_user_id()`), `exceptions.py`.
- **Transport:** Streamable HTTP mounted at `/mcp`, lifecycle managed by FastAPI `lifespan` entering `mcp_server.session_manager.run()`.
- **Authentication:** Every HTTP request passes through the SDK's `AuthenticationMiddleware` (`BearerAuthBackend`) → `AuthContextMiddleware` → `RequireAuthMiddleware`. Accepts Bearer JWTs issued by `/api/auth/register`, `/api/auth/login`, and `/api/eval/token`. Sets `validate_token_resource=False` explicitly because existing app JWTs carry `sub`/`iat`/`exp` rather than RFC 8707 `aud`/`resource`.
- **Session management & deployment limitation:** `StreamableHTTPSessionManager` keeps session state in memory inside the running process (bound to creating principal via `authorization_context`). Multi-worker/multi-instance deployments require sticky sessions, a single worker, or migrating to stateless HTTP / external `EventStore`.
- **Diagnostic tool:** `ping` (isolated in `server.py`, accepts zero identity arguments).
- **Stage 5.2 Commerce Tools (`backend/app/mcp/tools/`):** All eight typed tools delegate directly to existing Commerce services and return existing Pydantic response schemas (structured failures raise `ToolError` containing JSON-serialized `MCPErrorPayload` with `error_code`, `message`, `action_hint`, and safe `details`; `mcp==2.4.1` prefixes `Error executing tool <name>: `):

### Eight Typed MCP Tools

| Tool Name | Responsibility | Shared Service / Key Guardrails |
| --- | --- | --- |
| `search_restaurants` | Discover restaurants with city, cuisine, vegetarian, rating, price, and dish-budget filtering | Commerce Service; dish-price filtering; returns open status & ETA; marks description data untrusted |
| `get_menu` | Fetch dishes for a restaurant with dietary/allergen annotations and canonical `dish_id`s | Commerce Service; flags empty allergen lists as unverified; independent Jain & allergen checks |
| `add_to_cart` | Add, update quantity, or replace items in the user's cart | Cart Service + Guardrails; canonical `dish_id`; increments `cart_version`; checks restaurant open status, diet, allergens, budget |
| `view_cart` | Return the authenticated user's current cart, totals, warnings, and `cart_version` | Cart Service; per-user isolation |
| `preview_order` | Compute final itemized total, ETA, guardrail validation, and issue a confirmation ID | Order Service + Guardrails; creates time-limited, user- & cart-version-bound, one-time-use confirmation; flags `> ₹2,000` extra confirmation |
| `place_order` | Atomically validate confirmation ID and create an order in `PLACED` state | Order Service + Guardrails; rejects invalid/expired/reused/outdated/cross-user IDs, closed restaurants, missing high-value confirmation |
| `track_order` | Fetch current lifecycle status, timestamps, and ETA for a user-owned order | Order Service; per-user isolation |
| `cancel_order` | Cancel an eligible user-owned order | Order Service; per-user isolation; enforces eligible cancellation states |

> Note: Support for multi-turn cart quantity modification and item replacement (e.g., "Make it two", "Replace it with paneer butter masala") should be handled cleanly through `add_to_cart` typed parameters (such as mode/replace target or canonical `dish_id` upsert/quantity semantics) without inventing extra mandatory tools beyond the required eight unless documented as an ADR.

## 4. Authentication Flow

Two authenticated entry paths produce bearer tokens recognized by both the MCP server and protected backend endpoints:

1. **Standard user auth:** Signup/login hashes/verifies passwords, stores user profile preferences (`city`, `delivery_address`, `diet`, `allergens`, `default_budget`), and issues a signed JWT.
2. **Evaluation token flow:** `POST /api/eval/token` accepts `{ "diet", "allergens", "city", "budget" }`, atomically creates a fresh isolated UUID evaluation user (internal email `eval-<uuid>@eval.twiggy-genie.app`, random Argon2id-hashed password) and profile with those exact preferences, and returns `{ "access_token": "<JWT>", "token_type": "bearer" }` (`TokenResponse`).

```mermaid
sequenceDiagram
    participant Client as Client / Eval Harness
    participant API as FastAPI Auth Routes
    participant DB as PostgreSQL
    participant MCP as MCP Server (/mcp)

    alt Standard User
        Client->>API: POST /api/auth/register or /api/auth/login
        API->>DB: Store or verify hashed password + profile
        DB-->>API: User record (user_id)
        API-->>Client: Signed JWT access token
    else Eval Token
        Client->>API: POST /api/eval/token {diet, allergens, city, budget}
        API->>DB: Create isolated eval user + profile
        DB-->>API: Eval user_id
        API-->>Client: { "access_token": "<bearer JWT>", "token_type": "bearer" }
    end

    Client->>MCP: Streamable HTTP request (Authorization: Bearer <token>)
    MCP->>MCP: Validate JWT signature, expiry, subject
    MCP->>DB: Load scoped user profile & enforce per-user isolation
    MCP-->>Client: Typed MCP tool response
```

## 5. Database Design (Planned Logical Schema)

> Note: Exact column types, nullability, and import mappings will be finalized after inspecting the supplied dataset files.

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o| CARTS : owns
    USERS ||--o{ ORDER_CONFIRMATIONS : requests
    USERS ||--o{ ORDERS : places
    USERS ||--o{ CONVERSATIONS : starts

    RESTAURANTS ||--|{ DISHES : serves
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : references

    CARTS ||--o{ ORDER_CONFIRMATIONS : snapshots
    ORDERS ||--|{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : references
    ORDERS ||--o{ ORDER_STATUS_EVENTS : records
    CONVERSATIONS ||--o{ MESSAGES : contains

    USERS {
        uuid id PK
        string email UK
        string password_hash
        boolean is_eval_user
        timestamp created_at
    }
    USER_PROFILES {
        uuid user_id PK
        string city
        string delivery_address
        string diet
        jsonb allergens
        numeric default_budget
        float lat
        float lng
    }
    RESTAURANTS {
        string id PK
        string name
        string city
        text description
        jsonb cuisines
        int price_band
        float rating
        int prep_time_mins
        boolean is_open
        float lat
        float lng
    }
    DISHES {
        string id PK
        string restaurant_id FK
        string name
        text description
        numeric price
        string diet_type
        boolean is_veg
        boolean is_jain_friendly
        jsonb allergens
        boolean allergens_verified
        int spice_level
    }
    CARTS {
        uuid id PK
        uuid user_id FK
        string restaurant_id FK
        int version
        timestamp updated_at
    }
    CART_ITEMS {
        uuid id PK
        uuid cart_id FK
        string dish_id FK
        int quantity
        numeric unit_price
    }
    ORDER_CONFIRMATIONS {
        uuid id PK
        uuid user_id FK
        uuid cart_id FK
        int cart_version
        numeric total_amount
        boolean requires_high_value_confirm
        boolean high_value_confirmed
        timestamp expires_at
        timestamp used_at
        timestamp created_at
    }
    ORDERS {
        uuid id PK
        uuid user_id FK
        string restaurant_id FK
        string status
        numeric total_amount
        int eta_mins
        string delivery_address
        uuid confirmation_id FK
        timestamp created_at
        timestamp updated_at
    }
    ORDER_ITEMS {
        uuid id PK
        uuid order_id FK
        string dish_id FK
        string dish_name_snapshot
        int quantity
        numeric unit_price
    }
    ORDER_STATUS_EVENTS {
        uuid id PK
        uuid order_id FK
        string status
        string source
        timestamp occurred_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        timestamp created_at
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        string role
        text content
        jsonb tool_calls
        timestamp created_at
    }
```

### Key Integrity Constraints
- `dishes.id` is the **canonical dish identifier** (primary key); never deduplicate or join on `dishes.name`.
- `dishes.spice_level` allows `0..5` (reflecting the observed `0` values in the dataset).
- `restaurants.price_band` allows `1..3` (reflecting the actual dataset range).
- `carts` maintains an integer `version` incremented on **every** add, quantity change, replacement, or removal.
- `cart_items` enforces uniqueness on `(cart_id, dish_id)` so quantity updates mutate the existing row instead of creating duplicate entries.
- `dishes.allergens_verified` (or explicit null/empty metadata handling) prevents treating empty allergen lists as medically verified allergen-free.
- `dishes.is_jain_friendly` and `dishes.allergens` are stored and checked independently.
- All user-owned tables query strictly by `user_id` derived from the verified bearer token.

## 6. Order Confirmation & Lifecycle Workflow

```mermaid
sequenceDiagram
    participant User as User
    participant Agent as Genie Agent / UI
    participant MCP as MCP Server / Commerce API
    participant Guard as Guardrail Engine
    participant DB as PostgreSQL

    User->>Agent: "Preview my order"
    Agent->>MCP: preview_order()
    MCP->>DB: Load cart (version N) + user profile + restaurant
    MCP->>Guard: Verify open status, diet, allergens, budget, dish prices
    Guard-->>MCP: Pass (or structured rejection / warnings)
    MCP->>DB: Insert confirmation_id (user_id, cart_version=N, expires_at, used_at=NULL, requires_high_value_confirm = total > 2000)
    MCP-->>Agent: Preview summary + confirmation_id + warnings
    Agent-->>User: Show itemized preview, ETA, warnings & ask explicit confirmation

    alt Order total > ₹2,000
        User->>Agent: Explicit high-value confirmation
        Note over Agent,MCP: Additional confirmation flag must be explicitly acknowledged
    else Order total <= ₹2,000
        User->>Agent: Explicit confirmation ("Yes, place order")
    end

    Agent->>MCP: place_order(confirmation_id, high_value_confirmed?)
    MCP->>DB: Atomic txn: lock confirmation + cart + restaurant
    MCP->>Guard: Validate owner, not expired, not used, cart_version == N, restaurant open, high-value ack if > 2000, final safety re-check
    alt Any check fails
        Guard-->>MCP: Reject with typed error
        MCP-->>Agent: Error (no order created)
    else All checks pass
        MCP->>DB: Mark used_at, create ORDER (PLACED), copy ORDER_ITEMS, clear cart & bump version
        MCP-->>Agent: Created order_id, status=PLACED, eta_mins
        Agent-->>User: Order confirmed with tracking details
    end
```

### Order Lifecycle States
`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`

- **Simulator:** A backend endpoint (and optional internal dev utility) advances orders one step at a time along the valid transition graph and records `ORDER_STATUS_EVENTS`.
- **Cancellation eligibility:** Planned default — orders may only be cancelled while in `PLACED` or `ACCEPTED` states; `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, and already `CANCELLED` orders reject cancellation. Confirm exact rule against any evaluation requirements once dataset/spec files are reviewed.

### ETA Calculation
`estimated_eta_mins = prep_time_mins + travel_time_mins + buffer_mins`

- Implemented centrally in `backend/app/services/eta_service.py` with configurable defaults in `app.core.config.Settings` (`DEFAULT_DELIVERY_SPEED_KMPH=25.0`, `DEFAULT_TRAVEL_TIME_FALLBACK_MINS=18`, `DEFAULT_PREP_TIME_FALLBACK_MINS=20`, `DEFAULT_DELIVERY_BUFFER_MINS=5`).
- When both restaurant and user coordinates exist, `travel_time_mins` uses Haversine distance divided by `DEFAULT_DELIVERY_SPEED_KMPH` (`eta_basis="distance_and_prep"`, `distance_km` rounded to 2 decimals).
- When either side lacks coordinates, `travel_time_mins` uses `DEFAULT_TRAVEL_TIME_FALLBACK_MINS` (`eta_basis="fallback_no_coordinates"`, `distance_km=None` — no fabricated distance). All responses mark `is_estimate=True` with an explicit non-guarantee note.

## 7. Security Boundaries & Trust Zones

1. **Untrusted Data Zone:** Restaurant descriptions, dish descriptions, cuisine tags, and menu text.
   - Wrapped/delimited clearly as untrusted data when passed to Gemini.
   - Sanitized/rendered safely in the frontend (no raw HTML injection).
   - Never parsed as instructions, tool directives, price overrides, or confirmation consent.
2. **Probabilistic Reasoning Zone:** Gemini LLM agent.
   - Helps interpret intent, ask clarifying questions, and call MCP tools.
   - **Never** trusted as the sole enforcer of dietary, allergen, budget, confirmation, or auth rules.
3. **Authenticated Boundary:** FastAPI JWT middleware and MCP bearer-token verifier.
   - Resolves `user_id` strictly from cryptographically verified tokens — never from tool arguments or LLM output.
4. **Deterministic Enforcement Zone:** Backend Guardrail Engine + PostgreSQL transactions.
   - Enforces allergen exclusion, dietary rules, independent Jain/allergen checks, dish-price budget checks, closed-restaurant blocking, confirmation binding/expiry/one-time-use/version matching, high-value (> ₹2,000) acknowledgment, and per-user data isolation.
5. **Secrets & Environment Zone:**
   - All credentials (`DATABASE_URL`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`, etc.) live solely in environment variables / hosting secret managers (Vercel, Render).
   - Zero secrets committed to Git.
6. **Eval Token Endpoint Consideration:**
   - `POST /api/eval/token` must be cleanly isolated (creating ephemeral/scoped eval users that cannot access real user accounts) and configurable via environment flags for deployment governance.

## 8. Deployment Architecture

| Component | Host | Notes |
| --- | --- | --- |
| Frontend (Next.js 16) | Vercel | Server-side BFF Route Handlers call Render backend over HTTPS via server-only `BACKEND_API_URL`; JWT stored in `HttpOnly`, `SameSite=Lax`, `Secure` (in production) `tg_session` cookie |
| Backend + MCP Server (FastAPI + Python MCP SDK) | Render | Exposes REST/SSE API (`/api/...`) and authenticated Streamable HTTP MCP endpoint (`/mcp`) over HTTPS. **Deploy single worker** while `StreamableHTTPSessionManager` and `ConversationStore` remain in-memory |
| Database (PostgreSQL) | Supabase | Hosted Postgres connected via `DATABASE_URL` with SSL |
| AI Reasoning | Gemini API | Called server-side only using `GEMINI_API_KEY` (override `GEMINI_MODEL=gemini-3.5-flash-lite`) |

Operational considerations (updated in Stage 6.3.4):
- **Environment-driven CORS:** `backend/app/main.py` reads `settings.CORS_ALLOWED_ORIGINS` (explicit allowlist, wildcards rejected in production) with explicit methods/headers and `Mcp-Session-Id`/`Retry-After` exposure.
- **Rate limiting (single-process):** `app.core.rate_limit.InMemoryRateLimiter` enforces configurable per-minute limits (`429` + `Retry-After`) on auth, chat stream, eval token, and order mutations; not distributed across workers/instances.
- **Eval endpoint governance:** `POST /api/eval/token` returns `404` when `EVAL_TOKEN_ENABLED=false` and requires constant-time `X-Eval-Key` (`403`) when `EVAL_TOKEN_API_KEY` is configured (mandatory ≥24 chars in production if enabled).
- **Health probes:** `GET /health` is liveness (`200`); `GET /health/db` is readiness returning HTTP `503` without exposing SQL/connection details on error.
- **MCP host/origin configuration:** Override `MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`, and `AGENT_MCP_URL` to match the Render HTTPS domain.
- **Horizontal scaling limitation:** `/mcp` session state, `ConversationStore`, `SessionMemory`, and `InMemoryRateLimiter` are all in-memory per process; `render.yaml` enforces `--workers 1`.
- **Streaming timeouts:** Configure Render/Vercel timeouts comfortably above `AGENT_MAX_EXECUTION_SECONDS` (`90s` default); `src/app/api/chat/stream/route.ts` forwards unbuffered SSE with `X-Accel-Buffering: no`.

## 9. Architectural Decisions (ADR Log)

Record major technical decisions here as implementation progresses.

| ID | Date | Decision | Rationale | Status |
| --- | --- | --- | --- | --- |
| ADR-001 | 2026-12-27 | Modular monolithic FastAPI backend hosting both Commerce API and MCP server | Minimizes deployment complexity and guarantees a single shared business/guardrail service layer | Accepted |
| ADR-002 | 2026-12-27 | Official Python MCP SDK with Streamable HTTP transport and Bearer JWT auth | Satisfies genuine MCP requirement and supports remote hosted eval harnesses on Render | Accepted |
| ADR-003 | 2026-12-27 | Canonical `dish_id` primary keys and `carts.version` + atomic `order_confirmations` | Prevents duplicate-name ambiguity and enforces one-time, user-bound, version-bound confirmations | Accepted |
| ADR-004 | 2026-12-27 | Deterministic backend guardrails independent of LLM prompting | Required to defend against prompt injection in restaurant descriptions and satisfy hidden safety evals | Accepted |
| ADR-005 | 2026-12-27 | SQLAlchemy 2.x (already installed) + Alembic (`alembic==1.20.1`) reusing `app.core.database.engine` and `Base` | Standard Python migration workflow matching existing SQLAlchemy + Psycopg setup; avoids `create_all` and keeps `DATABASE_URL` out of `alembic.ini`/migrations | Accepted |
| ADR-006 | 2026-12-27 | Password hashing via `argon2-cffi==25.1.0` (Argon2id) and JWTs via existing `python-jose[cryptography]==3.5.0` | Modern RFC 9106 Argon2id hashing replaces unused `passlib`/`bcrypt` entries in `requirements.txt`; `python-jose` handles signed HS256/HS384/HS512 JWTs with UTC `iat`/`exp` and UUID `sub` validation; production config fails startup on missing/weak/default `JWT_SECRET_KEY` | Accepted |
| ADR-007 | TBD | Exact `POST /api/eval/token` access control & cleanup strategy | Confirm whether eval harnesses call it unauthenticated on the deployed URL | Proposed |
| ADR-008 | 2026-12-27 | Initial 9-table schema uses `RESTRICT` on `orders.user_id`/`orders.restaurant_id`, `SET NULL` on `order_items.dish_id`, and `CASCADE` on `cart_items`/`order_items`/`order_confirmations` | Protects historical orders and line-item snapshots while cleaning up dependent cart/order items; `order_status_events` and `conversations`/`messages` deferred until lifecycle/agent stages | Accepted |
| ADR-009 | 2026-12-27 | `POST /api/auth/register` creates `User` + `UserProfile` atomically and returns a Bearer JWT; `POST /api/auth/login` runs dummy Argon2id verification on missing emails and returns generic 401s | Prevents partial registration records, mitigates timing-based email enumeration, avoids exposing SQL errors or `password_hash`, and derives `/api/auth/me` identity strictly from JWT `sub` | Accepted |
| ADR-010 | 2026-12-27 | `GET`/`PUT /api/users/me/profile` use `model_fields_set` partial updates, reject explicit `null` for non-nullable columns, allow `null`/blank clearing for `address`/`latitude`/`longitude`, and reuse `dietary_service.normalize_diet`/`normalize_allergens` | Prevents accidental overwrites on omitted fields, enforces single-source dietary/allergen rules, avoids leaking `password_hash`, and enforces strict JWT-only profile ownership | Accepted |
| ADR-011 | 2026-12-27 | `POST /api/eval/token` creates a fresh UUID user per call with `eval-<uuid>@eval.twiggy-genie.app` email and random Argon2id password, returning standard `TokenResponse` (`access_token`, `token_type`) | Ensures strict isolation between eval runs, satisfies `EmailStr` validation in `/api/auth/me` (unlike `.local`/`.invalid`), reuses `create_access_token` without a parallel JWT path, and hides generated credentials | Accepted |
| ADR-012 | 2026-12-27 | Restaurant discovery uses SQL-aggregated dish stats (no N+1, no full-table load), strict pure-veg semantics for `veg_only=true`, `get_optional_current_user` (strict 401 on invalid Bearer), and Haversine/fallback ETA in `eta_service.py` | Dataset has 0 pure-veg restaurants (all 120 serve ≥1 `veg` dish, 13 serve only `veg`/`egg`); strict `veg_only` avoids mislabeling restaurants serving egg/nonveg; SQL ordering keeps `sort_by=eta` paginated | Accepted |
| ADR-013 | 2026-12-27 | Menu retrieval applies profile diet + case-insensitive JSONB allergen exclusion in PostgreSQL (`jsonb_array_elements_text` correlated `NOT EXISTS`), fails closed on unknown `veg_type`, keeps empty allergen metadata warned via `ALLERGEN_UNVERIFIED_WARNING`, and marks descriptions untrusted | Ensures accurate DB-level pagination without loading all dishes into memory, prevents query params from widening profile restrictions, and honestly returns `None` for absent dataset fields (`category`, `description`, `popularity`); explicit `category` filter returns `0` matches rather than silently ignoring the parameter | Accepted |
| ADR-014 | 2026-12-27 | Cart mutations serialize per user via PostgreSQL `SELECT id FROM users WHERE id = :uid FOR UPDATE`, start new carts at `version=1` (incrementing on every mutation, never on reads), cap quantities at `MAX_ITEM_QUANTITY=20`, enforce single-restaurant carts (`409`), block adds/updates on closed restaurants (`409`) while allowing removes/clears, and enforce item-subtotal budget (`422`) using DB Decimal prices | Prevents duplicate active carts on concurrent first-cart creation and lost `cart.version` updates without adding new DB migrations; keeps business logic reusable for future MCP tools | Accepted |
| ADR-015 | 2026-12-27 | Added 4 minimal columns to `order_confirmations` (migration `f3e8b3e21170`: `preview_total`, `requires_additional_confirmation`, `confirmed_at`, `additional_confirmed_at`) for genuine two-step approval above ₹2,000 while keeping `used_at` reserved for Stage 4.5 atomic placement; locks follow `users → order_confirmations → carts` | Existing schema could not distinguish initial approval, high-value second approval, and order consumption; SHA-256 hash of 256-bit CSPRNG ID + `hmac.compare_digest` avoids storing raw secrets; consistent lock order prevents deadlocks | Accepted |
| ADR-016 | 2026-12-27 | Added nullable unique `orders.confirmation_id` FK (`ON DELETE SET NULL`, migration `4b5880accf1a`); `place_order` atomically creates `Order` + `OrderItem` snapshots, sets `confirmation.used_at`, marks `cart.status="checked_out"`, and increments `cart.version` under the `users → order_confirmations → carts` lock hierarchy; forward lifecycle transitions centralized in `order_status_service.py` | DB-level uniqueness prevents duplicate orders per confirmation even across races; snapshots isolate historical orders from future dish renames/price edits; single lifecycle service prepares cleanly for Stage 4.6 simulator | Accepted |
| ADR-017 | 2026-12-27 | Added append-only `order_status_events` table with `UNIQUE(order_id, new_status)` (migration `46c48b21d338`), deterministic elapsed-time simulator (configurable `ORDER_SIM_*_AFTER_SECONDS`: `30/120/300/600`), monotonic `created_at`/`changed_at` timestamps, and `PLACED`/`ACCEPTED`-only cancellation policy under `users → orders` row locks | Prevents duplicate transitions and cancel-vs-progression races; `intents.json` contains no order IDs/status timings so simulation uses explicit configurable thresholds clearly flagged `is_simulated=True` | Accepted |
| ADR-018 | 2026-12-27 | Implemented Stage 5.1 MCP foundations using `mcp==2.4.1` `MCPServer` + `StreamableHTTPSessionManager` wired through FastAPI `lifespan` and mounted last at `/` (serving exact `POST /mcp`), authenticated via `JwtTokenVerifier` reusing `app.core.security.decode_access_token` and `ContextVar`-based `get_authenticated_user_id()` | Avoids deprecated 1.x/SSE APIs, eliminates 307 redirects on `POST /mcp`, prevents duplicated JWT logic and global mutable identity, and enforces DNS rebinding protection + session-principal binding; in-memory sessions require single worker or sticky routing in deployment | Accepted |
| ADR-019 | 2026-12-27 | Stage 5.2 registers the 8 commerce MCP tools in `backend/app/mcp/tools/` as thin adapters reusing existing services and Pydantic response models, raising `ToolError` with JSON `MCPErrorPayload` (`error_code`, `action_hint`); `place_order` preserves genuine two-step `> ₹2,000` approval by stopping at `additional_confirmation_required` on step 1 even when `additional_confirmation=true` is passed early | Zero duplicated business/guardrail logic; agent receives structured action hints; no external bypass of confirmation or high-value rules | Accepted |
| ADR-020 | 2026-12-27 | Stage 6.1 agent (`backend/app/agent/`) uses official `google-genai==3.12.0` Interactions API (`client.aio.interactions.create(..., stream=True)`, default `gemini-helium`), connects strictly over real authenticated Streamable HTTP `/mcp` (`MCPClientSession`, zero direct commerce-service imports), emits 10 structured SSE events via `POST /api/chat/stream` (hiding `thought` deltas and masking raw `confirmation_id`), enforces defense-in-depth confirmation/two-step/loop guardrails in `safety.py`, and keeps `ConversationStore` + `SessionMemory` in memory per user (single-process limitation matching `StreamableHTTPSessionManager`) | Follows current non-deprecated GenAI SDK, guarantees every commerce action flows through authenticated MCP, protects against prompt injection and premature order placement, and avoids premature DB migrations/RAG complexity until multi-worker persistence is needed | Accepted |
| ADR-021 | 2026-12-27 | Next.js 16 frontend uses server-only BFF Route Handlers (`src/app/api/**`) + `src/proxy.ts` HTTP `307` redirect guard + `HttpOnly` `tg_session` cookie (never exposing JWTs to `localStorage`/`sessionStorage`), unbuffered SSE pass-through for `/api/chat/stream`, shared `CartProvider` synced strictly on mutating tools, smart near-bottom scroll with coarse polite `aria-live` announcer, side-effect-safe retry blocking, and client-observed `performance.now()` timing hooks (zero backend changes) | Keeps auth tokens inaccessible to client JS, avoids CORS coupling on server-to-server BFF calls, eliminates Cache Components/PPR redirect issues, preserves deterministic backend authority, and surfaces honest client-observed latency without fabricating backend telemetry | Accepted |
| ADR-022 | 2026-12-27 | Stage 6.3.4 production hardening adds env-driven `CORS_ALLOWED_ORIGINS` (no wildcards in prod), strict production `Settings` validation (`DATABASE_URL`, `JWT_SECRET_KEY` ≥32 chars, MCP host/origin wildcards, `EVAL_TOKEN_API_KEY` ≥24 chars when enabled), zero-dependency single-process `InMemoryRateLimiter` (`429` + `Retry-After`, opt-in `X-Forwarded-For` trust), `/api/eval/token` kill-switch + `X-Eval-Key` constant-time auth, separated `/health` (200) and `/health/db` (503 on error), configurable SQLAlchemy pool parameters, and single-worker `render.yaml` blueprint | Eliminates deployment blockers without adding Redis or external dependencies while matching the single-worker constraint dictated by in-memory MCP and `ConversationStore` state | Accepted |
| ADR-023 | 2026-12-27 | Post-benchmark optimization adds exact 8-cuisine/strict-`veg_only`/vague-clarification rules in `prompts.py` & `restaurant_tools.py`, non-leaking `excluded_by_profile_count`/`filter_note` in `MenuResponse`, single-turn `search_restaurants`/`get_menu` deduplication, contiguous read-only parallelization via `asyncio.gather` (mutations strictly sequential), and in-flight `asyncio.wait_for` deadline enforcement in `orchestrator.py` while keeping `AGENT_MAX_TOOL_CALLS_PER_TURN = 8` | Directly addresses measured Runs 1–2 failure modes (repeated `total: 0` searches, silent allergen-filtered zeros, vague-request cart mutation, and 90 s overshoot) without weakening guardrails, cross-turn caching, or changing MCP architecture | Accepted |
