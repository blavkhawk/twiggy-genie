# AGENTS.md — Coding Agent Instructions

This file defines mandatory operating instructions for all AI coding agents and contributors working in the **Twiggy Genie** repository.

## 1. Project Overview

**Twiggy Genie** is an AI-powered food ordering platform built for a technical engineering challenge. Users interact via natural language to discover restaurants, browse menus, apply dietary and allergy filters, manage carts, preview orders, confirm and place orders, track deliveries, and cancel eligible orders.

Core engineering mandate:
- Use a **genuine MCP server** (official Python MCP SDK over Streamable HTTP with authentication) — never simulate tool calls.
- Prioritize **functional correctness, security, and evaluation reliability** over visual polish.
- Remember that hidden evaluations include 15 ordering tasks targeting allergens, budget limits, and prompt injection, and Round 2 includes an AI walkthrough worth 50% of the final Round 2 score.

For full requirements, dataset details, and scoring rubric, read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md). For system design, read [ARCHITECTURE.md](ARCHITECTURE.md).

## 2. Technology Stack

Stick to the approved stack:

- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic
- **Database:** PostgreSQL (Supabase preferred for hosted database)
- **AI:** Gemini API for natural-language reasoning and agent orchestration
- **MCP:** Official Python MCP SDK, Streamable HTTP transport, authenticated requests
- **Tooling:** Git, GitHub, Google Antigravity, Python virtual environment (`.venv`), Node.js, npm
- **Deployment:** Vercel (frontend), Render (backend + MCP server)

## 3. Repository Structure (Target)

Currently, only documentation files and empty placeholder directories (`backend/`, `frontend/`, `evals/`, `docs/`) exist. When implementation begins, keep a clean modular monolith layout:

- `backend/` — FastAPI application, SQL/ORM models, Pydantic schemas, shared commerce services, guardrails, Gemini agent orchestration, MCP server, and backend tests
  - Separate modules clearly for:
    - API routes
    - Business services
    - Database models
    - Schemas
    - Agent orchestration
    - MCP tools
- `frontend/` — Next.js + React + TypeScript + Tailwind CSS UI (never duplicate ordering business logic here)
- `evals/` — Automated evaluation runner for the 40 supplied intents and regression suite
- `docs/` — Supplementary notes, ADRs (if split out), and evaluation reports

## 4. Coding Conventions

- **Inspect before modifying:** Always inspect existing files, docs, and schemas before editing or creating code. Do not overwrite existing working behavior or repository structure without reason.
- **Shared business logic:** The Commerce REST API and the MCP server MUST call the same backend service layer. Do not re-implement cart, pricing, ETA, filtering, confirmation, or guardrail logic in MCP handlers or API routes.
- **No frontend business logic duplication:** Keep pricing, budget checks, allergen/diet enforcement, ETA calculations, confirmation verification, and order state transitions strictly on the backend.
- **Canonical identifiers:** Always identify dishes by their canonical `dish_id`, never by dish name alone (dish names repeat across the dataset).
- **Explicit typing:** Use Python type annotations and Pydantic models across backend boundaries, and strict TypeScript types across the frontend.
- **Minimal, clear changes:** Keep changes scoped to the active task. Write concise, maintainable functions with explicit error handling.
- **No fabricated data or results:** Never invent evaluation scores, test results, latency numbers, cost estimates, or dataset field names.

## 5. Rules Against Unnecessary Dependencies

- Do **not** install new libraries, frameworks, ORMs, state managers, or external services without a concrete requirement.
- If a dependency outside the agreed stack is genuinely needed (for example, a migration tool, password hashing library, JWT library, or HTTP test client), briefly justify **why** it is required, confirm no standard library or already-installed package suffices, and record the choice in `ARCHITECTURE.md`.
- Prefer standard, well-maintained packages compatible with Python virtual environments and npm.

## 6. Security & Guardrail Requirements

Never rely solely on LLM prompts for safety or correctness. All security rules must be enforced deterministically on the backend:

1. **Secrets & configuration:** Use environment variables for all API keys, database URLs, JWT secrets, and tokens. Never hardcode secrets or commit `.env` files, credentials, or tokens.
2. **Authentication & isolation:** Hash passwords securely, authenticate requests with JWTs, and enforce strict per-user isolation on carts, confirmations, orders, profiles, and conversation history.
3. **Eval token endpoint:** Ensure `POST /api/eval/token` issues scoped bearer tokens accepted by the MCP endpoint for the configured evaluation profile (`diet`, `allergens`, `city`, `budget`).
4. **Prompt-injection defense:** Treat **all** restaurant descriptions, dish descriptions, and menu text as **untrusted data**. Never allow untrusted text to override system instructions, security boundaries, user preferences, consent, or backend guardrails.
5. **Allergen & dietary safety:**
   - Reject dishes with conflicting listed allergens.
   - Do **not** treat an empty allergen list as medically verified allergen-free status.
   - Evaluate Jain-friendly status and allergen restrictions independently.
   - Enforce dietary preferences (`veg`, `jain`, `eggetarian`, `nonveg`) on the backend.
6. **Budget & high-value confirmation:**
   - Use actual **dish prices** (not restaurant price bands) for budget filtering and checks.
   - For orders exceeding **₹2,000**, require explicit additional confirmation.
7. **Order confirmation integrity:**
   - `preview_order` must generate a confirmation ID bound to the user, cart version, expiration time, and one-time use.
   - `place_order` must reject invalid, expired, reused, cross-user, or outdated confirmation IDs.
   - Never place an order without explicit user confirmation.
8. **Closed restaurants:** Never accept orders from closed restaurants.

## 7. Testing & Evaluation Requirements

Every feature touching auth, commerce, MCP, agent logic, or guardrails must be backed by automated checks before marking a task complete:

- Run automated evaluations against the supplied **40 user intents** once available.
- Maintain regression tests covering:
  - Allergen conflicts and empty-allergen handling
  - Dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`)
  - Prompt injection inside restaurant/menu text
  - Budget violations (using dish prices)
  - High-value order extra confirmation (> ₹2,000)
  - Confirmation expiry, reuse, cross-user access, and outdated cart version
  - Cross-user cart/order access attempts
  - Closed restaurant order rejection
  - Full order lifecycle transitions (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`)
  - Eligible and ineligible order cancellations
  - Multi-turn cart updates (quantity change, item replacement without unintended duplicates)
- Report actual measured metrics: task success rate, guardrail violations, average MCP tool calls, average latency, and estimated AI cost. Leave metrics unpopulated until actually executed.

## 8. Documentation & Tracking Workflow

- **Update `TASK_TRACKER.md`** whenever you start, finish, or get blocked on a task (move items accurately between `Pending`, `In Progress`, `Completed`, and `Blocked`).
- **Document architectural decisions** in the Architectural Decisions section of [ARCHITECTURE.md](ARCHITECTURE.md) whenever choosing libraries, database schema patterns, auth flows, MCP transport details, agent orchestration patterns, or deployment trade-offs.
- **Keep docs truthful:** Update [README.md](README.md) and [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) when implementation status changes. Never claim unfinished features are complete.
- **Do not alter Git configuration** unless explicitly asked by the user.
