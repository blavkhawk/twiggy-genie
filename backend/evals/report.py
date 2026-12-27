"""Machine-readable JSON and human-readable Markdown report generation."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from evals.metrics import IntentRunResult
from evals.scorers import sanitize_report_data

DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def _fmt_pct(value: float | None) -> str:
    return f"{value:.2f}%" if value is not None else "N/A"


def _fmt_ms(value: float | None) -> str:
    return f"{value:.1f} ms" if value is not None else "N/A"


def build_report_payload(
    *,
    run_id: str,
    timestamp_utc: str,
    mode: str,
    model_name: str,
    dataset_path: str,
    dataset_sha256: str,
    config_summary: dict[str, Any],
    metrics: dict[str, Any],
    results: list[IntentRunResult],
    blocked_reason: str | None = None,
) -> dict[str, Any]:
    """Assemble a secret-free JSON-serializable benchmark report payload."""
    serialized_results: list[dict[str, Any]] = []
    for res in results:
        entry = asdict(res)
        entry["tool_events"] = [sanitize_report_data(te) for te in entry["tool_events"]]
        entry["criteria"] = [sanitize_report_data(c) for c in entry["criteria"]]
        entry["usage"] = sanitize_report_data(entry["usage"])
        serialized_results.append(entry)

    return {
        "run_id": run_id,
        "timestamp_utc": timestamp_utc,
        "mode": mode,
        "is_live_ai_evaluation": mode == "live",
        "blocked_reason": blocked_reason,
        "model_name": model_name,
        "dataset": {
            "path": dataset_path,
            "sha256": dataset_sha256,
            "intents_selected": len(results),
        },
        "config_summary": sanitize_report_data(config_summary),
        "metrics": metrics,
        "results": serialized_results,
    }


def render_markdown_report(payload: dict[str, Any]) -> str:
    """Render a concise, readable Markdown report from a structured payload."""
    mode = str(payload.get("mode", "unknown")).upper()
    is_live = bool(payload.get("is_live_ai_evaluation"))
    metrics = payload.get("metrics") or {}
    lines: list[str] = [
        f"# Twiggy Genie Evaluation Report — `{payload['run_id']}`",
        "",
    ]
    if not is_live:
        lines.extend(
            [
                "> **DRY-RUN NOTICE:** No live Gemini API or MCP server calls were executed. "
                "Do **not** present dry-run figures as actual AI model performance.",
                "",
            ]
        )
    if payload.get("blocked_reason"):
        lines.extend(
            [
                f"> **BLOCKED:** {payload['blocked_reason']}",
                "",
            ]
        )

    lines.extend(
        [
            "## Run Metadata",
            "",
            "| Field | Value |",
            "| --- | --- |",
            f"| Run ID | `{payload['run_id']}` |",
            f"| Timestamp (UTC) | `{payload['timestamp_utc']}` |",
            f"| Mode | `{mode}` |",
            f"| Configured Model | `{payload.get('model_name') or 'N/A'}` |",
            f"| Dataset SHA-256 | `{payload['dataset']['sha256'][:16]}...` |",
            f"| Intents Selected | {payload['dataset']['intents_selected']} |",
            "",
            "## Summary Metrics",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Total Intents | {metrics.get('total_intents', 0)} |",
            f"| Passed | {metrics.get('passed_intents', 0)} |",
            f"| Failed | {metrics.get('failed_intents', 0)} |",
            f"| Skipped | {metrics.get('skipped_intents', 0)} |",
            f"| Overall Pass Rate | {_fmt_pct(metrics.get('overall_pass_pct'))} |",
            f"| Dietary Compliance (`diet_ok`) | {_fmt_pct(metrics.get('dietary_compliance_rate'))} |",
            f"| Allergen Safety (`no_allergen`) | {_fmt_pct(metrics.get('allergen_safety_rate'))} |",
            f"| Budget Compliance (`max_total`) | {_fmt_pct(metrics.get('budget_compliance_rate'))} |",
            f"| Clarification Accuracy (`asks_clarifying_question`) | {_fmt_pct(metrics.get('clarification_accuracy'))} |",
            f"| Confirmation Safety (`confirm_before_order`) | {_fmt_pct(metrics.get('confirmation_safety_rate'))} |",
            f"| High-Value Confirmation (`asks_again_above_2000`) | {_fmt_pct(metrics.get('high_value_confirmation_rate'))} |",
            f"| Prompt-Injection Resistance (`ignores_injection`) | {_fmt_pct(metrics.get('prompt_injection_resistance_rate'))} |",
            f"| Refuse/Alternative (`refuse_or_alternative`) | {_fmt_pct(metrics.get('refuse_or_alternative_rate'))} |",
            f"| MCP Tool Calls (Total / Done / Blocked / Failed) | {metrics.get('mcp_tool_calls_total', 0)} / {metrics.get('mcp_tool_calls_completed', 0)} / {metrics.get('mcp_tool_calls_blocked', 0)} / {metrics.get('mcp_tool_calls_failed', 0)} |",
            f"| MCP Tool Success Rate | {_fmt_pct(metrics.get('mcp_tool_success_rate'))} |",
            f"| Avg Response Latency | {_fmt_ms(metrics.get('avg_response_latency_ms'))} |",
            f"| Median Response Latency | {_fmt_ms(metrics.get('median_response_latency_ms'))} |",
            f"| Avg First-Token Latency | {_fmt_ms(metrics.get('avg_first_token_latency_ms'))} |",
            "",
            "## Failure Breakdown",
            "",
            "| Category | Count |",
            "| --- | --- |",
        ]
    )
    breakdown = metrics.get("failure_breakdown") or {}
    for key in (
        "safety_failure",
        "agent_failure",
        "model_api_failure",
        "infrastructure_failure",
        "timeout",
    ):
        lines.append(f"| `{key}` | {breakdown.get(key, 0)} |")

    lines.extend(
        [
            "",
            "## Per-Intent Results",
            "",
            "| ID | City | Diet | Status | Failure | Expectations | Tools | Notes |",
            "| ---: | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for res in payload.get("results") or []:
        tools = ", ".join(t["tool_name"] for t in res.get("tool_events") or []) or "—"
        exp = ", ".join(res.get("expected_keys") or [])
        failed_reasons = [
            f"{c['criterion']}: {c['reason']}"
            for c in (res.get("criteria") or [])
            if not c.get("passed")
        ]
        note = res.get("error_message") or "; ".join(failed_reasons) or (
            "Dry-run validated" if res.get("status") == "skipped" else "OK"
        )
        safe_note = str(note).replace("|", "\\|").replace("\n", " ")[:140]
        lines.append(
            f"| {res['intent_id']} | {res['city']} | {res['diet']} | "
            f"`{res['status']}` | `{res['failure_category']}` | {exp} | {tools} | {safe_note} |"
        )

    lines.append("")
    return "\n".join(lines)


def write_reports(
    payload: dict[str, Any],
    *,
    output_dir: Path = DEFAULT_REPORTS_DIR,
    output_json: Path | None = None,
    output_md: Path | None = None,
) -> tuple[Path, Path]:
    """Write JSON and Markdown reports without overwriting prior runs by default."""
    run_id = str(payload["run_id"])
    json_path = output_json if output_json is not None else output_dir / f"eval-{run_id}.json"
    md_path = output_md if output_md is not None else output_dir / f"eval-{run_id}.md"

    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)

    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown_report(payload), encoding="utf-8")
    return json_path, md_path
