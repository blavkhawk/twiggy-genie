# DEVELOPMENT_PLAN.md — Two-Day Implementation Roadmap

This plan sequences implementation over **2 focused days** in strict priority order to maximize rubric coverage, security, and evaluation reliability (core score: 100; hidden evals + Round 2 AI walkthrough readiness).

## Priority Order

1. Authentication and data model
2. Dataset import
3. Commerce API
4. Order lifecycle
5. MCP tools
6. Agent orchestration
7. Frontend
8. Guardrails
9. Evaluations
10. Deployment and documentation

> Note: Core deterministic guardrails are built alongside the Commerce API and MCP tools and hardened/audited explicitly in Phase 8.

---

## Day 1 — Backend Foundation, Data, Commerce API & MCP Server

### Phase 1: Authentication & Data Model (Hours 1–3)
**Goal:** Establish backend skeleton, PostgreSQL schema, auth, and eval token endpoint.
- Initialize `backend/` with FastAPI, Pydantic, Python `.venv`, and minimal approved dependencies.
- Document ORM/migration/auth library choices in `ARCHITECTURE.md` (ADR-005, ADR-006).
- Define schema tables: users, user_profiles, restaurants, dishes, carts, cart_items, order_confirmations, orders, order_items, order_status_events, conversations/messages.
- Implement signup/login with secure password hashing and JWT issuance/verification.
- Implement user profile endpoints (city, delivery address, diet, allergens, default budget) with strict per-user isolation.
- Implement `POST /api/eval/token` supporting `veg`, `jain`, `eggetarian`, `nonveg`, allergens, city, and budget; return `{ "token": "..." }`.
- **Exit criteria:** Auth & profile unit/API tests pass; eval token decodes to an isolated eval user.

### Phase 2: Dataset Import (Hours 3–4.5)
**Goal:** Reliably ingest all 120 restaurants, 3,000 dishes, and verify 40 intents.
- Inspect raw dataset files once added to the repo; verify exact field names and anomalies.
- Build an idempotent import script preserving canonical `dish_id`s.
- Handle known data observations:
  - Accept spice levels `0–5`.
  - Accept restaurant price bands `1–3`.
  - Preserve raw/unverified allergen semantics (do not mark empty allergen lists as verified allergen-free).
  - Keep `is_jain_friendly` separate from allergen lists.
  - Preserve malicious prompt-injection descriptions verbatim as untrusted text for eval fidelity (never strip them to cheat evals).
- **Exit criteria:** Row counts match 120 restaurants (20 × 6 cities) and 3,000 dishes; repeated runs are idempotent.

### Phase 3: Commerce API (Hours 4.5–7)
**Goal:** Shared service layer + REST endpoints for discovery, menus, carts, previews, and orders.
- Implement restaurant discovery with city, cuisine, vegetarian, rating, restaurant price band, and dish-price budget filters.
- Implement ETA calculation combining preparation time and distance-based travel estimate.
- Implement menu endpoint keyed by canonical `dish_id`.
- Implement cart management supporting add, quantity update, item replacement (no duplicate unintended items), removal, and `cart_version` bumping.
- Implement order preview generating a user-bound, cart-version-bound, time-limited, one-time-use confirmation ID (and flagging `> ₹2,000` extra confirmation).
- Implement atomic order placement enforcing confirmation validity and closed-restaurant rejection.
- **Exit criteria:** Full REST flow works end-to-end against Postgres with per-user isolation.

### Phase 4: Order Lifecycle & Simulator (Hours 7–8)
**Goal:** Complete tracking, cancellation, and status simulation.
- Implement order state machine: `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`.
- Record `order_status_events` audit entries on every transition.
- Implement order tracking endpoint and cancellation endpoint restricted to eligible states.
- Implement order-status simulator endpoint for testing and demo walkthroughs.
- **Exit criteria:** Invalid transitions and ineligible cancellations are rejected cleanly.

### Phase 5: MCP Server & 8 Typed Tools (Hours 8–10)
**Goal:** Genuine authenticated Streamable HTTP MCP server sharing Commerce business logic.
- Integrate official Python MCP SDK mounted at `/mcp` using Streamable HTTP transport.
- Enforce Bearer token authentication accepting both standard user JWTs and `POST /api/eval/token` tokens.
- Implement typed tool schemas and handlers delegating to the shared service layer:
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`
- Verify using an actual Python MCP client (`list_tools` + `call_tool`) rather than direct function calls.
- **Exit criteria:** External MCP client successfully completes discovery → menu → cart → modify → replace → preview → confirm → place → track → cancel.

---

## Day 2 — Agent Orchestration, Frontend, Guardrail Hardening, Evals & Deployment

### Phase 6: Gemini Agent Orchestration (Hours 1–3.5)
**Goal:** Natural-language multi-turn assistant driving the genuine MCP server.
- Integrate Gemini API with conversation history persistence.
- Connect the agent to `/mcp` via a genuine MCP client forwarding the user's Bearer token.
- Frame restaurant descriptions and menu text explicitly as **untrusted data** to resist prompt injection.
- Support:
  - Multi-turn context (quantity changes, item replacement without duplicate unintended items)
  - Clarifying questions when requests are ambiguous (e.g., multiple matching dish names)
  - Preference awareness (user city, diet, allergens, budget)
  - Explicit preview before ordering and explicit confirmation (plus extra confirmation above ₹2,000)
  - Structured tool-call trace emitted alongside replies
  - Token/latency/cost tracking hooks for evaluation reporting
- **Exit criteria:** Reference multi-turn scenario (`Find vegetarian food under ₹500` → `Add paneer tikka` → `Make it two` → `Replace it with paneer butter masala`) passes cleanly with visible MCP tool calls.

### Phase 7: Frontend (Hours 3.5–6)
**Goal:** Functional, clean Next.js + React + TypeScript + Tailwind UI without visual over-engineering.
- **Stage 6.2.1 (Complete):** Initialize `frontend/` with Next.js (`16.5.3`), React (`19.3.1`), strict TypeScript, Tailwind CSS (`4.3.3`), `lucide-react`, and `framer-motion`; implement cinematic dark food-tech design tokens, 7 bespoke local food photographs, floating glass navbar, split hero with craving prompt preview, sample-data trending restaurants, popular cuisines strip, Why Twiggy Genie cards, 3-step How It Works, footer, and honest `/coming-soon` placeholder route.
- **Stage 6.2.2 (Complete):** Implement `/login`, `/register`, protected `/account`, `AuthProvider`, `src/proxy.ts` redirect guard, and Next.js server-side HttpOnly cookie session bridge (`/api/auth/{login,register,logout,session}`) wired to existing FastAPI auth routes (zero `localStorage`/`sessionStorage` tokens, zero backend changes).
- **Stage 6.2.3 (Complete):** Build protected three-column AI workspace at `/chat` (`WorkspaceLayout`, `WorkspaceSidebar`, `ChatWorkspace`, `MessageComposer`, `SuggestionChips`, `SmartOrderPanel`, `OrderProgress`, `ConversationHistory`), responsive slide-over drawers, honest empty/disabled states, and link CTAs/post-login redirects to `/chat` (zero backend changes).
- **Stage 6.2.4 (Complete):** Live restaurant discovery (`/restaurants`) and detail/menu interface (`/restaurants/[restaurantId]`) via minimal Next.js BFF proxies forwarding the `HttpOnly` cookie as optional Bearer JWT, supporting full backend filters/sorting/pagination, dietary/allergen warnings, closed-restaurant banners, untrusted description notices, and `spice_level=0` (no add-to-cart yet, zero backend changes).
- **Stage 6.2.5 (Complete):** Live shared `CartProvider`, authenticated BFF routes (`/api/cart/**`, `/api/orders/**`), `Add to Cart` on menus, functional `SmartOrderPanel` (quantity controls, clear, authoritative totals, stale preview invalidation, explicit confirmation & two-step `> ₹2,000` gate), and protected `/orders/[orderId]` tracking view (zero backend changes).
- **Stage 6.2.6 (Complete):** Live Gemini SSE streaming (`/api/chat/stream` BFF proxy, `src/lib/sse.ts`), all 10 backend SSE events handled, expandable `ToolActivityCard` MCP traces, mutating-tool `CartProvider` sync, Stop/Retry controls, and confirmation/order-placed cards keeping `SmartOrderPanel` authoritative. Verified live with `gemini-3.5-flash-lite` + `/mcp` (zero backend changes).
- **Stage 6.2.7 (Complete):** UX polish, accessibility, performance instrumentation & responsive pass across workspace, discovery, cart/order, landing, and tracking views (smart near-bottom streaming scroll, turn-level `aria-live` announcer, client-observed SSE/tool timings, side-effect-safe retry blocking, drawer focus management + `Escape`, 5-stage order indicator, `useMemo` providers, `tabular-nums`, updated landing/sidebar links, and confirmed extension-origin hydration attributes). Verified `tsc --noEmit`, `eslint`, `next build` (23 routes), and `test_agent_unit.py` (7 passed); zero backend changes. Live Chrome screenshot QA unavailable (`DevToolsActivePort` absent).
- **Stage 6.2.8 (Complete — Local Audit & Readiness):** Full integration, security, env-template, and deployment-readiness audit. Created `backend/.env.example`, updated `frontend/.env.example`, updated all five docs (`README`, `PROJECT_CONTEXT`, `ARCHITECTURE`, `DEVELOPMENT_PLAN`, `TASK_TRACKER`), passed 27/27 offline backend unit/security tests + frontend `tsc`/`eslint`/`next build`. Documented pre-deployment blockers (`CORS_ORIGINS` hardcoded in `main.py`, MCP localhost defaults, `GEMINI_MODEL` default `gemini-helium`, `/health/db` 200-on-error, missing rate limiting, single-process in-memory state, and pending `evals/` harness). Not yet deployed.
- **Stage 6.3.3 (Complete — Evaluation Harness & Dry-Run):** Built repeatable benchmark under `backend/evals/` (`dataset.py`, `scorers.py`, `metrics.py`, `report.py`, `runner.py`, `README.md`) + `backend/tests/test_evals_framework.py` (11 passed in 30.01s). Supports all 40 intents in `intents.json` with deterministic evidence-based scorers for all 8 expectation flags, zero auto-confirmation, secret redaction, and non-overwriting JSON/Markdown reports. Dry-run verified (`--all --dry-run`: 40 validated/skipped, 0 passed; `--ids 1,2,3,4,5 --dry-run`: 5 validated/skipped). Live 40-intent Gemini run blocked inside this offline sandbox (`http://127.0.0.1:8000/health` unreachable). Zero frontend or production agent edits.
- **Stage 6.3.4 (Complete — Production Hardening & Readiness):** Env-driven `CORS_ALLOWED_ORIGINS`, strict production `Settings` checks, configurable SQLAlchemy pool params, zero-dependency single-process `InMemoryRateLimiter` (`429` + `Retry-After`) across auth/eval/chat/order-mutation routes, `/api/eval/token` `EVAL_TOKEN_ENABLED` + `X-Eval-Key` governance (also supported in `evals/runner.py`), `/health` liveness vs `/health/db` `503` readiness, updated `backend/.env.example`, and single-worker `render.yaml` blueprint (not deployed). Verified 53/53 offline backend tests + frontend `tsc`/`eslint`/`next build` (26/26 routes). Live DB/MCP/Gemini pytest suites not re-run in this offline sandbox.
- Build views (Stage 6.2.7+):
  - Genie chat SSE integration showing **visible MCP tool calls**, cart previews, unverified-allergen warnings, and explicit confirmation prompts (including extra step above ₹2,000)
  - Restaurant/menu browse view and cart summary backed solely by the REST API
  - Order tracking view with lifecycle timeline, cancellation button, and order-status simulator control
- **Exit criteria:** Complete user journey works in browser against local backend with zero duplicated business logic.

### Phase 8: Guardrails Hardening & Security Audit (Hours 6–7.5)
**Goal:** Verify all safety rules are deterministically enforced at the backend layer.
- Audit and add dedicated tests for:
  - Listed allergen rejection + empty allergen caveat
  - Dietary enforcement (`veg`, `jain`, `eggetarian`, `nonveg`) and independent Jain/allergen checks
  - Dish-price budget limits (edge cases where restaurant price band looks cheap but dish exceeds budget)
  - High-value (`> ₹2,000`) extra confirmation enforcement
  - Prompt-injection payloads inside restaurant descriptions (attempting price override, order without confirm, allergen bypass, cross-user read)
  - Closed restaurant blocking across cart/preview/place
  - Strict cross-user isolation across cart, preview, confirmation, order, track, and cancel
  - Confirmation invalid, expired, reused, and outdated `cart_version` rejections
- **Exit criteria:** Zero guardrail violations across security regression tests.

### Phase 9: Automated Evaluation Suite (Hours 7.5–9.5)
**Goal:** Run repeatable evals covering all 40 supplied intents + custom regression cases.
- Build `evals/` runner executing against the live/local API + MCP server (using `POST /api/eval/token`).
- Evaluate all 40 supplied intents plus regression tests for:
  - Allergens, diet, prompt injection, budget violations
  - Confirmation expiry, reuse, outdated cart version
  - Cross-user cart/order access
  - Closed restaurants, order lifecycle, cancellation
- Generate structured report containing **actual measured**:
  - Task success rate
  - Guardrail violations
  - Average MCP tool calls
  - Average latency
  - Estimated AI cost
- **Exit criteria:** Reproducible eval command and saved report with real numbers (never fabricated).

### Phase 10: Deployment & Final Documentation (Hours 9.5–12)
**Goal:** Ship hosted application and prepare for Round 2 AI walkthrough.
- Provision Supabase PostgreSQL database, apply schema, and import dataset.
- Deploy backend + MCP server to Render with env vars, HTTPS, and CORS configured.
- Deploy frontend to Vercel pointing to Render backend URL.
- Smoke-test auth, `POST /api/eval/token`, remote MCP Streamable HTTP connection, full agent ordering flow, and simulator.
- Update `README.md`, `ARCHITECTURE.md`, `PROJECT_CONTEXT.md`, and `TASK_TRACKER.md` with real setup instructions, deployed endpoints (no secrets), and verified eval metrics.
- Prepare concise walkthrough notes covering architecture, MCP design, guardrails, and known limitations.
- **Exit criteria:** Live URLs verified; all repo docs accurate and free of secrets.

---

## Key Risks & Mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Dataset files not yet present in repo | Blocks Phase 2 and Phase 9 | Request/verify dataset placement early; keep schema flexible until inspected |
| Prompt injection bypasses LLM reasoning | Fails hidden evals & Guardrails rubric (15 pts) | Enforce every safety rule deterministically in backend services; delimit untrusted text |
| Duplicate dish names cause wrong cart item | Wrong allergen/price/cart mutation | Require canonical `dish_id` everywhere; ask clarifying questions when ambiguous |
| Streamable HTTP MCP issues behind Render proxy | Fails MCP rubric (20 pts) & hidden harness | Test remote Streamable HTTP with an official MCP client right after deploying |
| Gemini rate limits or high latency | Slow evals / timeouts | Track per-turn latency & cost; add retries/backoff and compact prompt context |
| Eval token endpoint abuse if publicly exposed | Security risk | Scope strictly to isolated ephemeral eval users; document env flag governance |
