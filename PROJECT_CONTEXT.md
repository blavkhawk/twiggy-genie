# PROJECT_CONTEXT.md — Twiggy Genie Project Brief

## 1. Project Overview

**Twiggy Genie** is an AI-powered food ordering platform built for a technical engineering challenge. It enables users to order food through natural language while guaranteeing backend-enforced safety, transactional integrity, and interoperability via a genuine Model Context Protocol (MCP) server.

Users must be able to interact through natural language to:
- Discover restaurants
- Search restaurant menus
- Filter dishes according to dietary preferences
- Respect food allergies
- Manage shopping carts (including multi-turn updates and replacements)
- Preview orders
- Confirm and place orders
- Track orders
- Cancel eligible orders

The platform must expose a **genuine MCP server** using the official Python MCP SDK and Streamable HTTP transport — simulated tool calls are not acceptable.

## 2. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic |
| Database | PostgreSQL (Supabase preferred hosted database) |
| AI / Orchestration | Gemini API |
| MCP Server | Official Python MCP SDK, Streamable HTTP transport, authenticated requests |
| Development | Git, GitHub, Google Antigravity, Python venv, Node.js, npm |
| Deployment | Vercel (frontend), Render (backend) |

No unnecessary technologies should be introduced without explaining why they are required.

## 3. Dataset Information

### Scale & Coverage
- **Restaurants:** 120 total (20 per city across 6 cities)
- **Cities:** Bengaluru, Mumbai, Delhi, Hyderabad, Pune, Chennai
- **Dishes:** 3,000 total (25 dishes per restaurant)
- **Sample User Intents:** 40 intents for evaluation

> Note: Raw dataset files have not yet been placed into this repository at documentation-initialization time.

### Critical Data Observations & Risks
1. **Canonical Dish IDs:** Dish names are frequently repeated across restaurants and menus. Always treat **dish IDs** as the canonical identifier.
2. **Actual Budget Filtering:** Use actual **dish prices** for budget filtering and cart checks (not restaurant price bands).
3. **Prompt Injection in Data:** Some restaurant descriptions contain malicious prompt-injection instructions. Always treat restaurant descriptions and menu text as **untrusted data**.
4. **Empty Allergen Lists:** An empty allergen list must **not** be interpreted as medically verified allergen-free status. Surface uncertainty appropriately rather than guaranteeing safety.
5. **Independent Jain & Allergen Checks:** Jain-friendly status and allergen restrictions must be checked **independently** (a Jain dish can still contain listed allergens such as dairy or nuts, and vice versa).
6. **Spice Level Anomaly:** The dataset contains spice level `0` even though the dataset README documents levels `1–5`. Schema validation and filters must accept `0–5`.
7. **Price Band Anomaly:** Restaurant price bands range from `1` to `3` in the actual dataset.

Never allow restaurant descriptions or menu text to override application security, user preferences, consent, or backend guardrails.

## 4. Scoring Rubric

| Component | Points |
| --- | ---: |
| Auth and data model | 10 |
| Commerce API | 15 |
| MCP server | 20 |
| Agent quality | 20 |
| Guardrails | 15 |
| Evals | 10 |
| Engineering | 10 |
| Bonus | Up to 30 |

- **Total core score:** 100 points.
- **Final score cap:** 100 points.
- **Hidden evaluation:** Includes **15 ordering tasks** targeting allergens, budget enforcement, and prompt-injected text.
- **Round 2 AI walkthrough:** Worth **50% of the final Round 2 score**.
- **Strategic priority:** Functional correctness, security, and evaluation reliability take priority over visual polish.

## 5. Mandatory Functionality

### 5.1 Authentication & User Profiles
- User signup and login
- Secure password hashing
- JWT authentication
- User profiles storing:
  - City
  - Delivery address
  - Dietary preferences (`veg`, `jain`, `eggetarian`, `nonveg`)
  - Allergen preferences
  - Default budget
- Strict per-user data isolation

### 5.2 Evaluation Token Endpoint
- Endpoint: `POST /api/eval/token`
- Request payload:
  ```json
  {
    "diet": "veg",
    "allergens": ["dairy"],
    "city": "Mumbai",
    "budget": 500
  }
  ```
- Supported `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`
- Response payload:
  ```json
  {
    "access_token": "<JWT>",
    "token_type": "bearer"
  }
  ```
- The returned bearer token must authenticate against the MCP endpoint and scope requests to that evaluation user profile.

### 5.3 Commerce API
Must support:
- Restaurant discovery
- Cuisine filtering
- Vegetarian filtering
- Price filtering (dish-price aware)
- Rating filtering
- Delivery ETA calculation (must combine preparation time and distance-based travel estimates)
- Restaurant menus
- Cart management
- Order preview
- Order placement
- Order tracking
- Order cancellation

### 5.4 Order Lifecycle
Supported statuses:
1. `PLACED`
2. `ACCEPTED`
3. `PREPARING`
4. `OUT_FOR_DELIVERY`
5. `DELIVERED`

Must include an **order-status simulator** to advance orders through lifecycle states for testing and demos. Cancellation must only be permitted for eligible states (to be explicitly defined in the backend service, e.g., before preparation completes / prior to `OUT_FOR_DELIVERY` or `DELIVERED`; final rule documented in `ARCHITECTURE.md`).

### 5.5 MCP Server
Must implement these **eight typed tools** over Streamable HTTP with per-user authentication, typed schemas, real MCP client compatibility, and shared business logic with the Commerce API:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

### 5.6 Agent Quality (Genie)
Genie must support:
- Multi-turn conversations
- Quantity modifications
- Item replacement (updating the existing cart rather than creating unintended duplicates)
- Clarifying questions when requests are ambiguous
- Preference awareness (user city, diet, allergens, budget)
- Visible MCP tool calls in the user interface
- Cart previews before ordering
- Explicit user confirmation before placing orders

Reference multi-turn scenario:
> User: Find vegetarian food under ₹500.
> User: Add paneer tikka.
> User: Make it two.
> User: Replace it with paneer butter masala.
>
> Expected: Genie updates the existing cart item/selection instead of leaving duplicate unintended items.

### 5.7 Backend-Enforced Guardrails
All guardrails must be enforced in backend business logic (never prompt-only):
- Reject listed allergen conflicts
- Enforce dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`)
- Enforce budget limits (using dish prices)
- Require additional explicit confirmation for orders exceeding **₹2,000**
- Resist prompt injection embedded in restaurant/menu data
- Reject orders from closed restaurants
- Enforce strict per-user data isolation
- Validate confirmation tokens strictly on order placement

## 6. Important Business Rules

- **Confirmation workflow:** `preview_order` generates a confirmation ID that is:
  - Bound to the specific user
  - Bound to the current cart version
  - Time-limited (expires after a configured TTL)
  - One-time-use (consumed upon successful placement or invalidated on cart change)
- `place_order` must reject invalid, expired, reused, cross-user, or outdated confirmation IDs.
- **No implicit ordering:** Never place an order without explicit user confirmation.
- **High-value threshold:** Orders exceeding **₹2,000** require an explicit additional confirmation step.
- **Closed restaurants:** Closed restaurants must reject order placement (and ideally be flagged clearly during discovery and cart preview).
- **Empty allergens caveat:** Do not present dishes with empty allergen metadata as medically verified allergen-free.
- **Jain vs. allergen separation:** Check `jain` compatibility and allergen exclusions independently.

## 7. Current Development Status

- **Phase:** Stage 6.3.4 complete — production hardening, environment-driven CORS, in-memory rate limiting, eval-token governance, separated health probes, Render blueprint (`render.yaml`), and evaluation harness (`backend/evals/`) are ready locally. **Not yet deployed;** live 40-intent benchmark awaits approval and running backend connectivity.
- **Completed:**
  - Foundational documentation baseline (`AGENTS.md`, `PROJECT_CONTEXT.md`, `ARCHITECTURE.md`, `DEVELOPMENT_PLAN.md`, `TASK_TRACKER.md`, `README.md`, `.gitignore`)
  - Database models & Alembic migrations (`d69fd66fdbaf` → `f3e8b3e21170` → `4b5880accf1a` → `46c48b21d338`) applied to Supabase PostgreSQL
  - Idempotent dataset ingestion: 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`); 40 intents retained at `backend/app/data/source/intents.json`
  - Centralized dietary & allergen eligibility service (`veg`, `jain`, `eggetarian`, `nonveg`, independent allergen checks, unverified empty-allergen warnings)
  - Auth & user management (`POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `GET`/`PUT /api/users/me/profile`, `POST /api/eval/token`)
  - Full Commerce API: restaurant discovery & ETA, menu/dish retrieval, cart management, order preview & two-step confirmation (`> ₹2,000`), atomic order placement with `OrderItem` snapshots, order history/detail, simulated tracking with append-only `order_status_events`, and `PLACED`/`ACCEPTED`-only cancellation
  - End-to-end integration tests (`test_commerce_integration.py`, Journeys A–I + 40-intent commerce expectation mapping)
  - Stage 5.1 MCP server foundations (`mcp==2.4.1`, `backend/app/mcp/`): authenticated Streamable HTTP endpoint at `/mcp` reusing existing JWT verification (`register`/`login`/`eval` tokens), `ContextVar` user isolation, and temporary diagnostic `ping` tool verified via official MCP Python client
  - Stage 5.2 eight typed commerce MCP tools (`backend/app/mcp/tools/`): `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` delegating directly to shared Commerce services
  - Stage 5.3 MCP integration stress check & verification (`backend/tests/test_mcp_stress.py`): all 8 stress suites passed (incl. 10-client concurrency: 70/70 requests succeeded, 0 errors, avg `9006.4 ms`, p95 `19628.8 ms`, `0.94 req/s`, wall `74.50 s`, same-user 4-session race deduplicated to 1 row qty 4; 5 sequential + 5 simultaneous sessions clean with pool `checkedout=0`), and full regression passed (**184 passed, 0 failed in 25m 24s**)
  - Stage 6.1 Gemini agent orchestration (`backend/app/agent/`, `backend/app/api/chat.py`): official `google-genai==3.12.0` Interactions API, real authenticated Streamable HTTP `MCPClientSession` (8 commerce tools, zero direct commerce service imports), streaming SSE (`POST /api/chat/stream`, 10 structured events), owner-checked `GET /api/chat/conversations/{id}`, in-memory `ConversationStore` & `SessionMemory`, and deterministic `safety.py` confirmation/two-step/injection guardrails (`test_agent_unit.py`: 7 passed; `test_agent_integration.py`: 5 passed with scripted Gemini)
  - Live Gemini smoke tests: `gemini-3.5-flash-lite` passed standalone streaming (`7.46s`, `'PONG'`) and live Agent + MCP smoke test (`72.83s`, 2 `search_restaurants` calls, 13 deltas, 0 errors). `gemini-helium` timed out against the configured key.
  - Stages 6.2.1–6.2.7 Next.js 16 frontend: cinematic landing page, `/login`, `/register`, protected `/account`, `/chat` 3-column workspace, live `/restaurants` & `/restaurants/[restaurantId]`, shared `CartProvider` & `SmartOrderPanel` with explicit two-step `> ₹2,000` order flow, protected `/orders/[orderId]` simulated tracking, live SSE streaming + expandable `ToolActivityCard` traces, near-bottom streaming auto-scroll, coarse polite `aria-live` announcer, side-effect-safe retry blocking, drawer focus management, `useMemo` context values, and `tabular-nums` alignment (verified `tsc --noEmit`, `eslint`, `next build` — 23 routes)
  - Stage 6.2.8 final integration/readiness audit + Orders/Saved/SafeMarkdown/`/account` frontend refinement (26/26 routes compiled cleanly)
  - Stage 6.3.3 evaluation harness (`backend/evals/`, `test_evals_framework.py`: 11 passed; `--all --dry-run` validated 40 intents)
  - Stage 6.3.4 production hardening: env-driven `CORS_ALLOWED_ORIGINS` (no wildcards in prod), strict production `Settings` validation, `InMemoryRateLimiter` (`429` + `Retry-After`, single-process), `EVAL_TOKEN_ENABLED`/`EVAL_TOKEN_API_KEY` (`X-Eval-Key` constant-time check), `/health` liveness vs `/health/db` `503` readiness, configurable SQLAlchemy pool params, `render.yaml` (`--workers 1`), `backend/.env.example`, and `test_production_hardening.py` (53/53 offline backend tests passed; frontend `tsc`/`eslint`/`next build` passed)
  - Post-benchmark agent & eval optimization pass (Runs 1 & 2, intents 1–5): exact 8-cuisine + `veg_only` + vague-request clarification guidance (`prompts.py`, `restaurant_tools.py`), safe non-leaking `excluded_by_profile_count`/`filter_note` in `menu_service.py`/`menu_tools.py`, eval runner `tool_call_started` arg preservation + usage-token redaction fix + partial scoring on timeout/limit failures + aligned timeout, and single-turn read-only deduplication + contiguous read-only parallelization + in-flight deadline enforcement in `orchestrator.py` (verified 58/58 offline backend tests; live re-benchmark pending)
- **Known Limitations:** `StreamableHTTPSessionManager`, `ConversationStore`, `SessionMemory`, and `InMemoryRateLimiter` hold state in memory (single-worker only). Remote Supabase pooler latency (`pool_size=5, max_overflow=10`) caused elevated avg/p95 latency under 10 concurrent clients. `add_to_cart` covers add/increment only. No `saved_restaurants` backend table/API exists. Live Chrome screenshot QA unavailable (`DevToolsActivePort` absent). No frontend unit/E2E runner configured yet.
- **Not Started:** Live 40-intent benchmark execution and Render/Vercel deployment.
- **Note on AI Evaluation Results:** Commerce-layer and MCP guardrails are integration-tested; formal 40-intent natural-language agent benchmark metrics (task success rate, average tool calls, estimated AI cost) remain unpopulated until `evals/` is built and executed.
