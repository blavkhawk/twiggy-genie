# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering platform built for a technical engineering challenge. It pairs a natural-language assistant (**Genie**) with a **genuine Model Context Protocol (MCP) server** (`mcp==2.4.1`, Streamable HTTP + Bearer JWT auth) and deterministic backend guardrails so users can safely discover restaurants, browse menus, manage carts, preview and confirm orders, track simulated deliveries, and cancel eligible orders.

> **Project Status (Stage 6.2.8):** Full-stack implementation complete locally — FastAPI + Supabase PostgreSQL + Commerce API + authenticated `/mcp` server (8 tools) + Gemini Interactions API agent (`POST /api/chat/stream` SSE) + Next.js 16 frontend (landing, auth, restaurant discovery & menus, live shared cart, explicit two-step `> ₹2,000` order confirmation, simulated tracking, and streaming chat workspace with live MCP tool traces). **Not yet deployed;** automated AI 40-intent evaluation harness (`evals/`) and deployment-config hardening items listed below remain pending.

---

## Documentation Index

- [AGENTS.md](AGENTS.md) — Coding agent instructions, conventions, security, and testing rules
- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) — Project brief, dataset observations, scoring rubric, and business rules
- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture, MCP design, auth flow, schema, confirmation workflow, and ADR log (ADR-001 through ADR-021)
- [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) — Prioritized two-day implementation roadmap
- [TASK_TRACKER.md](TASK_TRACKER.md) — Live implementation checklist (`Pending`, `In Progress`, `Completed`, `Blocked`)

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js `16.5.3` (App Router, Turbopack, Cache Components), React `19.3.1`, TypeScript `5`, Tailwind CSS `4.3.3`, `lucide-react`, `framer-motion` |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic |
| Database | PostgreSQL (Supabase hosted) |
| AI Orchestration | Official Google GenAI SDK (`google-genai==3.12.0`, Interactions API; smoke-tested with `gemini-3.5-flash-lite`) |
| MCP Server | Official Python MCP SDK (`mcp==2.4.1`, Streamable HTTP at `/mcp`, Bearer JWT auth) |
| Auth & Security | Argon2id (`argon2-cffi==25.1.0`), JWT (`python-jose[cryptography]==3.5.0`), HttpOnly `tg_session` cookie BFF bridge |
| Deployment Targets | Vercel (frontend), Render (backend + MCP server) — not yet deployed |

---

## Repository Layout

```text
twiggy-genie/
├── backend/              # FastAPI app, SQLAlchemy models, Alembic (4 migrations), Commerce API, MCP server (/mcp), Gemini agent (/api/chat/stream), 23 pytest files, .env.example
├── frontend/             # Next.js 16 App Router UI (23 routes), BFF Route Handlers, src/proxy.ts, .env.example
├── evals/                # Placeholder — automated 40-intent evaluation runner not yet created
├── docs/                 # Placeholder — supplementary docs & reports
├── .gitignore
├── AGENTS.md
├── ARCHITECTURE.md
├── DEVELOPMENT_PLAN.md
├── PROJECT_CONTEXT.md
├── README.md
└── TASK_TRACKER.md
```

---

## API Endpoints & MCP Tools

### Backend REST & SSE Endpoints
- **Health:** `GET /`, `GET /health`, `GET /health/db`
- **Auth:** `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- **Profile:** `GET /api/users/me/profile`, `PUT /api/users/me/profile`
- **Eval Token:** `POST /api/eval/token`
- **Discovery & Menus:** `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}`
- **Cart:** `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
- **Orders:** `POST /api/orders/preview`, `POST /api/orders/confirm`, `POST /api/orders/place`, `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/orders/{order_id}/track`, `POST /api/orders/{order_id}/cancel`
- **AI Chat:** `POST /api/chat/stream` (SSE), `GET /api/chat/conversations/{conversation_id}`

### MCP Server (`POST /mcp`, Streamable HTTP + Bearer JWT)
8 commerce tools delegating directly to the shared backend service layer (plus diagnostic `ping`):
1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

---

## Local Development Setup

Never commit real API keys, passwords, JWT secrets, or `.env` / `.env.local` files.

### Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # populate DATABASE_URL, JWT_SECRET_KEY, GEMINI_API_KEY, GEMINI_MODEL
alembic upgrade head
python -m app.data.seed
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local   # set BACKEND_API_URL=http://127.0.0.1:8000
npm run dev
```

---

## Verification & Test Commands

### Backend
```bash
cd backend
# Fast offline unit & security tests (no DB/Gemini required):
python -m pytest tests/test_agent_unit.py tests/test_dietary_service.py tests/test_security.py -q

# Full suite (requires reachable Supabase PostgreSQL + dataset seeded):
python -m pytest -v

# MCP auth & transport checks:
python -m pytest tests/test_mcp_auth.py tests/test_mcp_transport.py -v
```

### Frontend
```bash
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

> Note: There is currently no frontend unit/E2E test suite configured in `frontend/package.json`.

---

## Key Security Safeguards
- **HttpOnly BFF session bridge:** JWTs never enter browser `localStorage` or `sessionStorage`; Next.js Route Handlers store the JWT in an `HttpOnly`, `SameSite=Lax` (`Secure` in production) cookie (`tg_session`).
- **Environment-driven production config & CORS:** `CORS_ALLOWED_ORIGINS` is env-driven (rejecting wildcards in production); `Settings` fails startup if `JWT_SECRET_KEY` (<32 chars/default), `DATABASE_URL`, bare `*` MCP hosts/origins, or `EVAL_TOKEN_API_KEY` (when `EVAL_TOKEN_ENABLED=true`) are invalid in production.
- **Single-process in-memory rate limiting:** Configurable per-minute limits (`RATE_LIMIT_*`) return HTTP `429` with `Retry-After` on `/api/auth/register`, `/api/auth/login`, `/api/chat/stream`, `/api/eval/token`, and `/api/orders/{preview,confirm,place}`.
- **Eval endpoint governance:** `POST /api/eval/token` supports `EVAL_TOKEN_ENABLED=false` (`404`) and constant-time `X-Eval-Key` enforcement via `EVAL_TOKEN_API_KEY` (`403`; mandatory in production when enabled).
- **Separate health probes:** `GET /health` is a fast liveness check (`200`); `GET /health/db` is a DB readiness check returning HTTP `503` without leaking SQL/connection errors.
- **Backend-authoritative commerce:** Prices, subtotals, budgets, dietary compatibility (`veg`, `jain`, `eggetarian`, `nonveg`), independent allergen conflicts, unverified empty-allergen warnings, and closed-restaurant blocks are enforced deterministically on the backend.
- **Confirmation integrity:** CSPRNG confirmation IDs (only SHA-256 hash stored), 10-minute TTL, `cart.version` & `preview_total` binding, one-time consumption, and genuine two-step approval above ₹2,000.
- **Prompt-injection defense:** Restaurant/menu text is treated strictly as untrusted data and wrapped/delimited before reaching Gemini; `safety.py` blocks unconfirmed `place_order` calls, masks tokens, and hides hidden reasoning.

---

## Deployment Blueprint & Remaining Limitations
- **Render blueprint:** `render.yaml` configures `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` with `healthCheckPath: /health` and `sync: false` secrets (not auto-deployed).
- **Single-worker constraint:** `StreamableHTTPSessionManager` (`/mcp`), `ConversationStore`, `SessionMemory`, and `InMemoryRateLimiter` store state in memory inside one process. Do **not** scale to multiple workers/instances without externalizing state (Redis / PostgreSQL).
- **MCP host/origin configuration:** Override `MCP_ISSUER_URL`, `MCP_RESOURCE_SERVER_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS`, and `AGENT_MCP_URL` for the deployed Render HTTPS domain.
- **Gemini model override:** `config.py` defaults `GEMINI_MODEL` to `gemini-helium` (timed out in smoke tests); `render.yaml` explicitly sets `GEMINI_MODEL=gemini-3.5-flash-lite`.
- **Stateless JWT logout:** Logout clears the browser cookie only; tokens remain valid until expiry (60 min default).
- **Saved Restaurants backend:** No `saved_restaurants` table or API exists yet (`/saved` renders an honest informational view).
- **MCP cart scope:** MCP exposes the 8 required tools only (`add_to_cart` covers add/increment; remove/replace/clear are REST-only).
- **Live 40-intent benchmark pending:** Dry-run validated in Stage 6.3.3 (`backend/evals/`); live execution awaits approval and reachable Supabase/Gemini outside the sandbox.
