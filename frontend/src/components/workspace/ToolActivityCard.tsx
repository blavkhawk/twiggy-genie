"use client";

import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  ShieldAlert,
} from "lucide-react";
import type { ToolActivityItem } from "@/types/workspace";

const TOOL_LABELS: Record<
  string,
  { running: string; completed: string; failed: string }
> = {
  search_restaurants: {
    running: "Searching restaurants...",
    completed: "Searched restaurants",
    failed: "Restaurant search failed",
  },
  get_menu: {
    running: "Checking restaurant menus...",
    completed: "Checked restaurant menu",
    failed: "Menu lookup failed",
  },
  add_to_cart: {
    running: "Adding dishes to your cart...",
    completed: "Updated your cart",
    failed: "Could not update cart",
  },
  view_cart: {
    running: "Checking your current cart...",
    completed: "Checked your cart",
    failed: "Could not check cart",
  },
  preview_order: {
    running: "Preparing your order preview...",
    completed: "Prepared order preview",
    failed: "Order preview failed",
  },
  place_order: {
    running: "Placing confirmed order...",
    completed: "Placed order",
    failed: "Order placement blocked or failed",
  },
  track_order: {
    running: "Checking order status...",
    completed: "Checked order status",
    failed: "Order tracking failed",
  },
  cancel_order: {
    running: "Cancelling order...",
    completed: "Cancelled order",
    failed: "Order cancellation failed",
  },
};

function getLabel(item: ToolActivityItem): string {
  const entry = TOOL_LABELS[item.toolName];
  if (!entry) {
    if (item.status === "running") return `Running ${item.toolName}...`;
    if (item.status === "completed") return `Completed ${item.toolName}`;
    return `${item.toolName} ${item.status}`;
  }
  if (item.status === "running") return entry.running;
  if (item.status === "completed") return entry.completed;
  return entry.failed;
}

function formatDuration(durationMs?: number): string | null {
  if (durationMs === undefined || !Number.isFinite(durationMs) || durationMs < 0) {
    return null;
  }
  if (durationMs < 1000) return `${Math.round(durationMs)} ms`;
  return `${(durationMs / 1000).toFixed(1)} s`;
}

export function ToolActivityCard({ item }: { item: ToolActivityItem }) {
  const [expanded, setExpanded] = useState(false);
  const durationLabel = formatDuration(item.durationMs);
  const hasDetails = Boolean(
    (item.arguments && Object.keys(item.arguments).length > 0) ||
      (item.resultSummary && Object.keys(item.resultSummary).length > 0) ||
      item.errorCode ||
      item.message ||
      durationLabel
  );

  return (
    <div
      className={`rounded-xl border text-xs transition ${
        item.status === "failed" || item.status === "blocked"
          ? "border-red-500/35 bg-red-500/[0.07]"
          : item.status === "completed"
            ? "border-[#39B878]/25 bg-[#121614]/80"
            : "border-[#FF6B24]/30 bg-[#1B1311]/85"
      }`}
    >
      <button
        type="button"
        disabled={!hasDetails}
        aria-expanded={hasDetails ? expanded : undefined}
        onClick={() => hasDetails && setExpanded((prev) => !prev)}
        className="flex min-h-9 w-full items-center justify-between gap-2 px-3 py-2 text-left disabled:cursor-default"
      >
        <span className="flex min-w-0 items-center gap-2">
          {item.status === "running" ? (
            <Loader2
              className="h-3.5 w-3.5 shrink-0 animate-spin text-[#FF8A3D] motion-reduce:animate-none"
              aria-hidden="true"
            />
          ) : item.status === "completed" ? (
            <CheckCircle2
              className="h-3.5 w-3.5 shrink-0 text-[#39B878]"
              aria-hidden="true"
            />
          ) : item.status === "blocked" ? (
            <ShieldAlert
              className="h-3.5 w-3.5 shrink-0 text-[#D6A45B]"
              aria-hidden="true"
            />
          ) : (
            <AlertCircle
              className="h-3.5 w-3.5 shrink-0 text-red-400"
              aria-hidden="true"
            />
          )}
          <span className="truncate font-medium text-[#E6E0E2]">
            {getLabel(item)}
          </span>
          <span className="hidden rounded bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px] text-[#81787B] sm:inline">
            {item.toolName}
          </span>
        </span>

        <span className="flex shrink-0 items-center gap-2 text-[#81787B]">
          {durationLabel && (
            <span className="font-mono text-[10px] tabular-nums text-[#81787B]">
              {durationLabel}
            </span>
          )}
          {hasDetails &&
            (expanded ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            ))}
        </span>
      </button>

      {expanded && hasDetails && (
        <div className="space-y-2 border-t border-white/[0.06] px-3 py-2.5 text-[11px] text-[#B5ADB0]">
          {durationLabel && (
            <p className="font-mono text-[10px] tabular-nums text-[#81787B]">
              Client-observed duration: {durationLabel}
            </p>
          )}
          {item.message && (
            <p className={item.status === "blocked" ? "text-[#EED5AC]" : "text-red-200"}>
              {item.message}
            </p>
          )}
          {item.actionHint && (
            <p className="text-[11px] text-[#B5ADB0]">{item.actionHint}</p>
          )}
          {item.errorCode && (
            <p className="font-mono text-[10px] text-[#D6A45B]">
              code: {item.errorCode}
            </p>
          )}
          {item.arguments && Object.keys(item.arguments).length > 0 && (
            <div>
              <p className="mb-1 text-[10px] font-semibold tracking-wider text-[#81787B] uppercase">
                Arguments
              </p>
              <pre className="workspace-scroll overflow-x-auto rounded-lg bg-black/40 p-2 font-mono text-[10px] text-[#D8D0D2]">
                {JSON.stringify(item.arguments, null, 2)}
              </pre>
            </div>
          )}
          {item.resultSummary && Object.keys(item.resultSummary).length > 0 && (
            <div>
              <p className="mb-1 text-[10px] font-semibold tracking-wider text-[#81787B] uppercase">
                Result Summary
              </p>
              <pre className="workspace-scroll overflow-x-auto rounded-lg bg-black/40 p-2 font-mono text-[10px] text-[#D8D0D2]">
                {JSON.stringify(item.resultSummary, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
