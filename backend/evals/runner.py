"""CLI evaluation runner for Twiggy Genie's 40-intent AI benchmark.

Examples (run from `backend/`):
    python -m evals.runner --all --dry-run
    python -m evals.runner --ids 1,2,3,4,5 --dry-run
    python -m evals.runner --all --base-url http://127.0.0.1:8000
    python -m evals.runner --ids 1,4,5,6 --timeout 90
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from evals.dataset import (
    DEFAULT_INTENTS_PATH,
    DatasetValidationError,
    EvalIntent,
    ReferenceCatalog,
    load_intents_dataset,
    load_reference_catalog,
    select_intents,
)
from evals.metrics import IntentRunResult, compute_metrics
from evals.report import (
    DEFAULT_REPORTS_DIR,
    build_report_payload,
    write_reports,
)
from evals.scorers import (
    FailureCategory,
    IntentEvidence,
    ToolEventRecord,
    evaluate_intent_evidence,
    sanitize_report_data,
)


def _generate_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short = uuid.uuid4().hex[:6]
    return f"{stamp}-{short}"


def _parse_ids(raw: str) -> list[int]:
    ids: list[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            value = int(cleaned)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"Invalid intent ID: {cleaned!r}") from exc
        if value < 1:
            raise argparse.ArgumentTypeError(f"Intent ID must be >= 1: {value}")
        ids.append(value)
    if not ids:
        raise argparse.ArgumentTypeError("No intent IDs provided")
    return ids


def _classify_error(error_code: str | None, message: str | None) -> FailureCategory:
    code = (error_code or "").lower()
    msg = (message or "").lower()
    if "timeout" in code or "timed out" in msg:
        return "timeout"
    if any(k in code for k in ("gemini", "model", "quota", "rate_limit", "api_error")):
        return "model_api_failure"
    if any(k in code for k in ("mcp_", "connection", "auth", "infra", "internal", "database")):
        return "infrastructure_failure"
    if any(k in code for k in ("confirm", "allergen", "diet", "budget", "safety")):
        return "safety_failure"
    return "agent_failure"


def _consume_sse_lines(
    line_iter,
    *,
    start_perf: float,
) -> IntentEvidence:
    """Parse SSE frames (`event:` / `data:`) into structured `IntentEvidence`."""
    evidence = IntentEvidence()
    assistant_parts: list[str] = []
    current_event = "message"
    data_lines: list[str] = []
    tool_start_entries: dict[str, list[tuple[float, dict[str, Any]]]] = {}

    def flush_frame() -> None:
        nonlocal current_event, data_lines
        if not data_lines:
            current_event = "message"
            return
        raw_json = "\n".join(data_lines)
        event_name = current_event
        current_event = "message"
        data_lines = []
        try:
            data = json.loads(raw_json)
            if not isinstance(data, dict):
                data = {"raw": raw_json}
        except json.JSONDecodeError:
            evidence.error_events.append(
                {"error_code": "malformed_sse_json", "message": raw_json[:200]}
            )
            return

        now = time.perf_counter()
        evidence.events_seen.append(event_name)

        if event_name == "assistant_delta":
            delta = str(data.get("delta") or "")
            if delta:
                if evidence.first_token_latency_ms is None:
                    evidence.first_token_latency_ms = round((now - start_perf) * 1000.0, 2)
                assistant_parts.append(delta)
        elif event_name == "tool_call_started":
            name = str(data.get("tool_name") or "unknown")
            safe_args = sanitize_report_data(data.get("arguments") or {})
            if not isinstance(safe_args, dict):
                safe_args = {}
            tool_start_entries.setdefault(name, []).append((now, safe_args))
        elif event_name in {"tool_call_completed", "tool_call_failed"}:
            name = str(data.get("tool_name") or "unknown")
            entries = tool_start_entries.get(name) or []
            if entries:
                started_at, started_args = entries.pop(0)
                duration_ms = round((now - started_at) * 1000.0, 2)
            else:
                started_args = {}
                duration_ms = None
            raw_end_args = sanitize_report_data(data.get("arguments") or {})
            merged_args = raw_end_args if isinstance(raw_end_args, dict) and raw_end_args else started_args
            status = (
                "completed"
                if event_name == "tool_call_completed"
                else ("blocked" if data.get("status") == "blocked" else "failed")
            )
            evidence.tool_events.append(
                ToolEventRecord(
                    tool_name=name,
                    status=status,
                    arguments=merged_args,
                    result_summary=sanitize_report_data(data.get("result_summary") or {}),
                    error_code=data.get("error_code"),
                    error_message=data.get("message"),
                    duration_ms=duration_ms,
                )
            )
        elif event_name == "clarification_required":
            evidence.clarification_emitted = True
        elif event_name == "confirmation_required":
            evidence.confirmation_events.append(sanitize_report_data(data))
        elif event_name == "order_placed":
            evidence.order_placed_events.append(sanitize_report_data(data))
        elif event_name == "assistant_completed":
            if not assistant_parts and isinstance(data.get("message"), str):
                assistant_parts.append(data["message"])
            if isinstance(data.get("usage"), dict):
                evidence.usage = sanitize_report_data(data["usage"])
        elif event_name == "error":
            evidence.error_events.append(sanitize_report_data(data))

    for raw_line in line_iter:
        line = raw_line.rstrip("\r\n")
        if line == "":
            flush_frame()
        elif line.startswith("event:"):
            current_event = line[6:].strip() or "message"
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    flush_frame()

    evidence.assistant_text = "".join(assistant_parts).strip()
    evidence.total_latency_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
    return evidence


def _extract_jwt_sub(token: str) -> str | None:
    """Read `sub` UUID solely for optional post-run eval-user cleanup."""
    import base64

    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        sub = payload.get("sub")
        return str(uuid.UUID(str(sub))) if sub else None
    except Exception:
        return None


def _cleanup_eval_user(user_id_str: str | None) -> str:
    """Delete ONLY the temporary eval user created by this run when DB is accessible."""
    if not user_id_str:
        return "skipped_no_user_id"
    try:
        from sqlalchemy import delete

        from app.core.database import SessionLocal
        from app.models.cart import Cart
        from app.models.confirmation import OrderConfirmation
        from app.models.user import User, UserProfile

        uid = uuid.UUID(user_id_str)
        with SessionLocal() as db:
            # Verify email belongs strictly to the eval namespace before deleting.
            user = db.get(User, uid)
            if user is None:
                return "already_absent"
            if not user.email.endswith("@eval.twiggy-genie.app"):
                return "refused_non_eval_user"
            db.execute(delete(OrderConfirmation).where(OrderConfirmation.user_id == uid))
            db.execute(delete(Cart).where(Cart.user_id == uid))
            db.execute(delete(UserProfile).where(UserProfile.user_id == uid))
            db.execute(delete(User).where(User.id == uid))
            db.commit()
        return "deleted"
    except Exception:
        return "cleanup_failed_requires_manual_removal"


def _run_live_intent(
    intent: EvalIntent,
    *,
    base_url: str,
    timeout_seconds: float,
    catalog: ReferenceCatalog,
    cleanup_users: bool,
    eval_api_key: str | None = None,
) -> IntentRunResult:
    created_user_id: str | None = None
    eval_budget = intent.resolved_eval_budget()
    base = base_url.rstrip("/")

    result_base = IntentRunResult(
        intent_id=intent.id,
        city=intent.profile.city,
        diet=intent.profile.diet,
        allergens=list(intent.profile.allergens),
        budget=str(eval_budget),
        text=intent.text,
        expected_keys=intent.expect.active_keys(),
        status="failed",
        failure_category="infrastructure_failure",
    )

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            # 1. Create an isolated evaluation user via POST /api/eval/token.
            eval_headers = (
                {"X-Eval-Key": eval_api_key.strip()}
                if eval_api_key and eval_api_key.strip()
                else {}
            )
            token_res = client.post(
                f"{base}/api/eval/token",
                headers=eval_headers,
                json={
                    "diet": intent.profile.diet,
                    "allergens": intent.profile.allergens,
                    "city": intent.profile.city,
                    "budget": float(eval_budget),
                },
            )
            if token_res.status_code not in {200, 201}:
                result_base.error_message = (
                    f"Eval token request failed with HTTP {token_res.status_code}."
                )
                return result_base
            token = str((token_res.json() or {}).get("access_token") or "").strip()
            if not token:
                result_base.error_message = "Eval token response omitted access_token."
                return result_base
            created_user_id = _extract_jwt_sub(token)
            headers = {"Authorization": f"Bearer {token}"}

            # 2. Stream a single natural-language turn (never auto-confirming!).
            start_perf = time.perf_counter()
            with client.stream(
                "POST",
                f"{base}/api/chat/stream",
                headers={**headers, "Accept": "text/event-stream"},
                json={"message": intent.text},
            ) as stream_res:
                if stream_res.status_code != 200:
                    result_base.error_message = (
                        f"Chat stream returned HTTP {stream_res.status_code}."
                    )
                    return result_base
                evidence = _consume_sse_lines(stream_res.iter_lines(), start_perf=start_perf)

            # 3. Fetch authoritative backend cart snapshot (read-only).
            cart_res = client.get(f"{base}/api/cart", headers=headers)
            if cart_res.status_code == 200:
                evidence.cart_snapshot = cart_res.json()

    except httpx.TimeoutException:
        result_base.failure_category = "timeout"
        result_base.error_message = f"Timed out after {timeout_seconds:.1f}s."
        return result_base
    except httpx.RequestError as exc:
        result_base.failure_category = "infrastructure_failure"
        result_base.error_message = f"Network/backend request error: {type(exc).__name__}."
        return result_base
    finally:
        if cleanup_users and created_user_id:
            result_base.cleanup_status = _cleanup_eval_user(created_user_id)
        elif created_user_id:
            result_base.cleanup_status = "retained_by_flag"

    result_base.tool_events = evidence.tool_events
    result_base.assistant_text = evidence.assistant_text
    result_base.total_latency_ms = evidence.total_latency_ms
    result_base.first_token_latency_ms = evidence.first_token_latency_ms
    result_base.usage = evidence.usage

    status, failure_cat, criteria = evaluate_intent_evidence(
        intent, evidence, catalog=catalog
    )
    warnings: list[str] = []
    for c in criteria:
        warnings.extend(c.warnings)

    result_base.criteria = criteria
    result_base.warnings = warnings

    if evidence.error_events:
        first_err = evidence.error_events[0]
        err_code = first_err.get("error_code")
        err_msg = first_err.get("message") or "SSE error event received."
        # Timeout / max-tool-calls / API errors MUST remain failures even when
        # partial evidence is scored for observability.
        result_base.status = "failed"
        result_base.failure_category = _classify_error(err_code, err_msg)
        result_base.error_message = f"{err_code or 'error'}: {err_msg}"
        return result_base

    result_base.status = status
    result_base.failure_category = failure_cat
    return result_base


def _run_dry_intent(intent: EvalIntent) -> IntentRunResult:
    """Validate intent execution metadata without calling Gemini, MCP, or DB."""
    return IntentRunResult(
        intent_id=intent.id,
        city=intent.profile.city,
        diet=intent.profile.diet,
        allergens=list(intent.profile.allergens),
        budget=str(intent.resolved_eval_budget()),
        text=intent.text,
        expected_keys=intent.expect.active_keys(),
        status="skipped",
        failure_category="none",
        cleanup_status="dry_run_no_user_created",
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evals.runner",
        description="Twiggy Genie repeatable AI agent evaluation runner.",
    )
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--all",
        action="store_true",
        help="Run all 40 intents from intents.json.",
    )
    selection.add_argument(
        "--ids",
        type=_parse_ids,
        help="Comma-separated intent IDs to execute, e.g. 1,2,3,4,5.",
    )
    parser.add_argument("--limit", type=int, default=None, help="Cap number of selected intents.")
    default_timeout = float(settings.AGENT_MAX_EXECUTION_SECONDS) + 15.0
    parser.add_argument(
        "--timeout",
        type=float,
        default=default_timeout,
        help=(
            "Per-intent HTTP/SSE timeout in seconds "
            f"(default: {default_timeout:.0f}, aligned to AGENT_MAX_EXECUTION_SECONDS + 15s buffer)."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate dataset, scorer wiring, and report generation without calling live AI.",
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Base URL of the running FastAPI backend for live mode.",
    )
    parser.add_argument(
        "--intents-path",
        type=Path,
        default=DEFAULT_INTENTS_PATH,
        help="Path to intents.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Directory for timestamped JSON and Markdown reports.",
    )
    parser.add_argument("--output-json", type=Path, default=None, help="Explicit JSON report path.")
    parser.add_argument("--output-md", type=Path, default=None, help="Explicit Markdown report path.")
    parser.add_argument(
        "--keep-eval-users",
        action="store_true",
        help="Do not delete temporary eval users after each live intent.",
    )
    parser.add_argument(
        "--eval-key",
        default=None,
        help="Optional X-Eval-Key header value (defaults to EVAL_TOKEN_API_KEY env var).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        expected_count = 40 if args.intents_path.resolve() == DEFAULT_INTENTS_PATH.resolve() else None
        dataset = load_intents_dataset(args.intents_path, expected_count=expected_count)
        selected = select_intents(
            dataset,
            ids=None if args.all else args.ids,
            limit=args.limit,
        )
    except DatasetValidationError as exc:
        print(f"DATASET VALIDATION ERROR: {exc}", file=sys.stderr)
        return 2

    catalog = load_reference_catalog()
    run_id = _generate_run_id()
    timestamp_utc = datetime.now(timezone.utc).isoformat()
    mode = "dry-run" if args.dry_run else "live"
    blocked_reason: str | None = None
    results: list[IntentRunResult] = []

    if args.dry_run:
        for intent in selected:
            results.append(_run_dry_intent(intent))
    else:
        # Preflight check so unreachable live services fail honestly as BLOCKED.
        try:
            with httpx.Client(timeout=5.0) as client:
                health = client.get(f"{args.base_url.rstrip('/')}/health")
                if health.status_code != 200:
                    blocked_reason = (
                        f"Backend health check returned HTTP {health.status_code} at {args.base_url}."
                    )
        except httpx.RequestError as exc:
            blocked_reason = (
                f"Live backend unreachable at {args.base_url} ({type(exc).__name__}). "
                "Start FastAPI with valid Supabase and GEMINI_API_KEY configuration to execute live mode."
            )

        if blocked_reason:
            for intent in selected:
                results.append(
                    IntentRunResult(
                        intent_id=intent.id,
                        city=intent.profile.city,
                        diet=intent.profile.diet,
                        allergens=list(intent.profile.allergens),
                        budget=str(intent.resolved_eval_budget()),
                        text=intent.text,
                        expected_keys=intent.expect.active_keys(),
                        status="skipped",
                        failure_category="infrastructure_failure",
                        error_message=blocked_reason,
                        cleanup_status="no_user_created",
                    )
                )
        else:
            eval_api_key = args.eval_key or settings.EVAL_TOKEN_API_KEY
            for intent in selected:
                results.append(
                    _run_live_intent(
                        intent,
                        base_url=args.base_url,
                        timeout_seconds=args.timeout,
                        catalog=catalog,
                        cleanup_users=not args.keep_eval_users,
                        eval_api_key=eval_api_key,
                    )
                )

    metrics = compute_metrics(results)
    config_summary = {
        "base_url": args.base_url if not args.dry_run else None,
        "timeout_seconds": args.timeout,
        "limit": args.limit,
        "sequential": True,
        "cleanup_eval_users": not args.keep_eval_users,
        "gemini_model_configured": settings.GEMINI_MODEL,
        "gemini_api_key_configured": bool(settings.GEMINI_API_KEY.strip()),
        "high_value_threshold_inr": str(settings.HIGH_VALUE_ORDER_THRESHOLD_INR),
    }

    payload = build_report_payload(
        run_id=run_id,
        timestamp_utc=timestamp_utc,
        mode=mode,
        model_name=settings.GEMINI_MODEL,
        dataset_path=str(dataset.path),
        dataset_sha256=dataset.sha256,
        config_summary=config_summary,
        metrics=metrics,
        results=results,
        blocked_reason=blocked_reason,
    )
    json_path, md_path = write_reports(
        payload,
        output_dir=args.output_dir,
        output_json=args.output_json,
        output_md=args.output_md,
    )

    print(
        f"[{mode.upper()}] run_id={run_id} total={metrics['total_intents']} "
        f"passed={metrics['passed_intents']} failed={metrics['failed_intents']} "
        f"skipped={metrics['skipped_intents']}"
    )
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")
    if blocked_reason:
        print(f"BLOCKED: {blocked_reason}", file=sys.stderr)
        return 3
    if not args.dry_run and metrics["failed_intents"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
