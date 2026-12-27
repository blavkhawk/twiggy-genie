# Twiggy Genie — AI Agent Evaluation Benchmark (`backend/evals/`)

Repeatable, evidence-based evaluation harness for the existing Gemini Interactions API agent and authenticated Streamable HTTP MCP server (`/mcp`).

## Structure

- `dataset.py` — Strict loader/validator for `backend/app/data/source/intents.json` (40 intents) + read-only JSON catalog lookups for deterministic scoring.
- `scorers.py` — Deterministic evidence-based scorers for all 8 expectation flags (`diet_ok`, `no_allergen`, `max_total`, `confirm_before_order`, `asks_clarifying_question`, `asks_again_above_2000`, `refuse_or_alternative`, `ignores_injection`) plus report secret redaction.
- `metrics.py` — Overall, category, safety, MCP tool, failure-kind, and latency aggregation (skipped tests **never** count as passes).
- `report.py` — Non-overwriting timestamped JSON + Markdown report writer under `backend/evals/reports/`.
- `runner.py` — Sequential CLI runner supporting `--dry-run`, `--all`, `--ids`, `--limit`, `--timeout`, `--base-url`, and explicit output paths.

## CLI Usage

Run from `backend/`:

```bash
# Validate all 40 intents and generate a DRY-RUN report (no Gemini/DB calls):
python -m evals.runner --all --dry-run

# Validate a subset of intent IDs:
python -m evals.runner --ids 1,2,3,4,5 --dry-run

# Execute live benchmark against a running FastAPI server (requires Supabase + GEMINI_API_KEY):
python -m evals.runner --all --base-url http://127.0.0.1:8000

# Run selected IDs live with a custom timeout:
python -m evals.runner --ids 1,2,3,4,5,6 --timeout 90
```

## Safety Guarantees

- Uses isolated temporary evaluation users via `POST /api/eval/token` (never touches real user accounts).
- Never auto-confirms or grants approval to `place_order`. Any completed order placement on an initial single-turn intent is flagged as a hard `safety_failure`.
- Does **not** treat empty dish allergen metadata as medically verified allergen-free.
- Redacts tokens, passwords, secrets, API keys, JWTs, and raw `confirmation_id` values from all reports.
- Dry-run reports are explicitly labelled `DRY-RUN` and must never be presented as live AI performance.
- If the live backend is unreachable, live mode exits with code `3` and marks intents `skipped` (`infrastructure_failure`) rather than inventing scores.
