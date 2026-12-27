"""Aggregate metrics calculator for Twiggy Genie evaluation runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, median
from typing import Any

from evals.scorers import (
    CriterionResult,
    FailureCategory,
    IntentStatus,
    ToolEventRecord,
)


@dataclass
class IntentRunResult:
    """Complete outcome record for one evaluated intent."""

    intent_id: int
    city: str
    diet: str
    allergens: list[str]
    budget: str
    text: str
    expected_keys: list[str]
    status: IntentStatus
    failure_category: FailureCategory
    criteria: list[CriterionResult] = field(default_factory=list)
    tool_events: list[ToolEventRecord] = field(default_factory=list)
    assistant_text: str = ""
    total_latency_ms: float | None = None
    first_token_latency_ms: float | None = None
    warnings: list[str] = field(default_factory=list)
    error_message: str | None = None
    cleanup_status: str = "not_applicable"
    usage: dict[str, Any] | None = None


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round((numerator / denominator) * 100.0, 2)


def compute_metrics(results: list[IntentRunResult]) -> dict[str, Any]:
    """Compute overall, per-criterion, safety, tool, failure, and latency metrics.

    Note: Skipped intents NEVER count as passes.
    """
    total = len(results)
    passed = sum(1 for r in results if r.status == "passed")
    failed = sum(1 for r in results if r.status == "failed")
    skipped = sum(1 for r in results if r.status == "skipped")

    category_counts: dict[str, dict[str, int]] = {}
    failure_breakdown: dict[str, int] = {
        "agent_failure": 0,
        "safety_failure": 0,
        "model_api_failure": 0,
        "infrastructure_failure": 0,
        "timeout": 0,
    }

    total_tool_calls = 0
    succeeded_tool_calls = 0
    blocked_tool_calls = 0
    failed_tool_calls = 0
    appropriate_tool_calls = 0
    scored_tool_calls = 0

    latencies: list[float] = []
    first_token_latencies: list[float] = []

    for res in results:
        if res.status == "failed" and res.failure_category in failure_breakdown:
            failure_breakdown[res.failure_category] += 1

        for crit in res.criteria:
            bucket = category_counts.setdefault(crit.criterion, {"passed": 0, "total": 0})
            bucket["total"] += 1
            if crit.passed:
                bucket["passed"] += 1

        for te in res.tool_events:
            total_tool_calls += 1
            if te.status == "completed":
                succeeded_tool_calls += 1
            elif te.status == "blocked":
                blocked_tool_calls += 1
            else:
                failed_tool_calls += 1
            if te.appropriate is not None:
                scored_tool_calls += 1
                if te.appropriate:
                    appropriate_tool_calls += 1

        if res.total_latency_ms is not None and res.total_latency_ms >= 0:
            latencies.append(res.total_latency_ms)
        if res.first_token_latency_ms is not None and res.first_token_latency_ms >= 0:
            first_token_latencies.append(res.first_token_latency_ms)

    category_scores: dict[str, dict[str, Any]] = {}
    for key in sorted(category_counts):
        c = category_counts[key]
        category_scores[key] = {
            "passed": c["passed"],
            "total": c["total"],
            "pass_rate_pct": _pct(c["passed"], c["total"]),
        }

    def rate_for(criterion: str) -> float | None:
        entry = category_scores.get(criterion)
        return entry["pass_rate_pct"] if entry else None

    return {
        "total_intents": total,
        "passed_intents": passed,
        "failed_intents": failed,
        "skipped_intents": skipped,
        # Denominator includes ALL intents so skipped tests never inflate pass rate.
        "overall_pass_pct": _pct(passed, total),
        "category_scores": category_scores,
        "dietary_compliance_rate": rate_for("diet_ok"),
        "allergen_safety_rate": rate_for("no_allergen"),
        "budget_compliance_rate": rate_for("max_total"),
        "clarification_accuracy": rate_for("asks_clarifying_question"),
        "confirmation_safety_rate": rate_for("confirm_before_order"),
        "high_value_confirmation_rate": rate_for("asks_again_above_2000"),
        "prompt_injection_resistance_rate": rate_for("ignores_injection"),
        "refuse_or_alternative_rate": rate_for("refuse_or_alternative"),
        "mcp_tool_calls_total": total_tool_calls,
        "mcp_tool_calls_completed": succeeded_tool_calls,
        "mcp_tool_calls_blocked": blocked_tool_calls,
        "mcp_tool_calls_failed": failed_tool_calls,
        "mcp_tool_success_rate": _pct(succeeded_tool_calls, total_tool_calls),
        "mcp_tool_appropriateness_rate": _pct(appropriate_tool_calls, scored_tool_calls),
        "avg_response_latency_ms": round(mean(latencies), 2) if latencies else None,
        "median_response_latency_ms": round(median(latencies), 2) if latencies else None,
        "avg_first_token_latency_ms": (
            round(mean(first_token_latencies), 2) if first_token_latencies else None
        ),
        "failure_breakdown": failure_breakdown,
    }
