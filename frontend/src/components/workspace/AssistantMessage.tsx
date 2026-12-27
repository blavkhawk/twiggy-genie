"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import {
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  RotateCcw,
  ShieldAlert,
  ShoppingCart,
  Sparkles,
} from "lucide-react";
import { SafeMarkdown } from "@/components/workspace/SafeMarkdown";
import { ToolActivityCard } from "@/components/workspace/ToolActivityCard";
import type { WorkspaceMessage } from "@/types/workspace";

interface AssistantMessageProps {
  message: WorkspaceMessage;
  onRetry?: (prompt: string) => void;
  onOpenCartPanel?: () => void;
}

export function AssistantMessage({
  message,
  onRetry,
  onOpenCartPanel,
}: AssistantMessageProps) {
  const {
    content,
    timestamp,
    isStreaming,
    toolActivities = [],
    clarificationRequired,
    confirmationNotice,
    orderPlaced,
    errorMessage,
    interrupted,
    retryPrompt,
    retryBlockedReason,
    timings,
  } = message;

  const hasTimingFooter =
    timings &&
    (timings.totalMs !== undefined || timings.firstDeltaMs !== undefined);

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.2, ease: "easeOut" }}
      className="flex items-start gap-3"
    >
      <span
        aria-hidden="true"
        className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_16px_rgba(255,107,36,0.28)]"
      >
        <Sparkles className="h-4 w-4 text-white" />
      </span>

      <div className="flex min-w-0 flex-1 flex-col items-start gap-2">
        {/* Compact MCP tool activity cards */}
        {toolActivities.length > 0 && (
          <div className="w-full max-w-[94%] space-y-1.5 sm:max-w-[85%]">
            {toolActivities.map((item) => (
              <ToolActivityCard key={item.id} item={item} />
            ))}
          </div>
        )}

        {/* Clarification badge */}
        {clarificationRequired && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#D6A45B]/35 bg-[#D6A45B]/10 px-2.5 py-0.5 text-[10px] font-semibold tracking-wider text-[#D6A45B] uppercase">
            <HelpCircle className="h-3 w-3" aria-hidden="true" />
            Clarification Requested
          </span>
        )}

        {/* Streaming / final assistant text in a subtle dark glass container */}
        {(content || isStreaming) && (
          <div className="w-full max-w-[94%] rounded-2xl rounded-tl-sm border border-white/[0.09] bg-gradient-to-b from-[#171213]/88 to-[#100D0E]/92 px-4 py-3.5 shadow-[0_10px_30px_-18px_rgba(0,0,0,0.85)] backdrop-blur-md sm:max-w-[85%] sm:px-5 sm:py-4">
            {content ? (
              <div className="relative">
                <SafeMarkdown content={content} isStreaming={isStreaming} />
                {isStreaming && (
                  <span
                    aria-hidden="true"
                    className="mt-1 inline-block h-4 w-1.5 rounded-sm bg-[#FF8A3D] align-middle opacity-85 motion-safe:animate-pulse"
                  />
                )}
              </div>
            ) : toolActivities.length === 0 ? (
              <p className="flex items-center gap-1.5 text-sm text-[#B5ADB0]">
                Thinking...
                <span
                  aria-hidden="true"
                  className="inline-block h-4 w-1.5 rounded-sm bg-[#FF8A3D] align-middle opacity-85 motion-safe:animate-pulse"
                />
              </p>
            ) : null}
          </div>
        )}

        {/* Explicit confirmation safeguard card (never exposes raw confirmation tokens) */}
        {confirmationNotice && (
          <div className="w-full max-w-[94%] space-y-2 rounded-2xl border border-[#FF6B24]/45 bg-[#390D12]/45 p-3.5 text-xs sm:max-w-[85%]">
            <div className="flex items-center gap-2 font-semibold text-[#FF8A3D]">
              <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                {confirmationNotice.stage === "additional" ||
                confirmationNotice.requiresAdditionalConfirmation
                  ? "Additional High-Value Confirmation Required (> ₹2,000)"
                  : "Explicit Confirmation Required"}
              </span>
            </div>
            <p className="leading-relaxed text-[#E6E0E2]">
              {confirmationNotice.message ||
                "Review the authoritative summary in the Smart Order Panel before explicitly approving placement."}
            </p>
            {confirmationNotice.previewTotal && (
              <p className="text-[11px] text-[#D6A45B]">
                Preview total: ₹{Number(confirmationNotice.previewTotal).toFixed(2)}
              </p>
            )}
            {onOpenCartPanel && (
              <button
                type="button"
                onClick={onOpenCartPanel}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-[#FF6B24]/50 bg-[#FF6B24]/15 px-3 text-[11px] font-semibold text-[#FF8A3D] transition hover:bg-[#FF6B24]/25 xl:hidden"
              >
                <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
                Review in Cart Panel
              </button>
            )}
          </div>
        )}

        {/* Order placed confirmation card */}
        {orderPlaced && (
          <div className="w-full max-w-[94%] space-y-2 rounded-2xl border border-[#39B878]/40 bg-[#39B878]/10 p-3.5 text-xs sm:max-w-[85%]">
            <div className="flex items-center gap-2 font-semibold text-[#39B878]">
              <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Order Placed · {orderPlaced.status}
                {orderPlaced.total ? ` · ₹${Number(orderPlaced.total).toFixed(2)}` : ""}
              </span>
            </div>
            <p className="break-all font-mono text-[10px] text-[#C9F5DD]">
              Order ID: {orderPlaced.orderId}
            </p>
            <Link
              href={`/orders/${encodeURIComponent(orderPlaced.orderId)}`}
              className="inline-flex min-h-8 items-center rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-3.5 text-[11px] font-semibold text-[#080808] transition hover:brightness-110"
            >
              Track Order
            </Link>
          </div>
        )}

        {/* Error state with safe manual retry */}
        {errorMessage && (
          <div
            role="alert"
            className="w-full max-w-[94%] space-y-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-3.5 text-xs text-red-200 sm:max-w-[85%]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400"
                aria-hidden="true"
              />
              <p>{errorMessage}</p>
            </div>
            {retryBlockedReason ? (
              <p className="rounded-xl border border-[#D6A45B]/35 bg-[#D6A45B]/10 px-3 py-2 text-[11px] leading-relaxed text-[#EED5AC]">
                {retryBlockedReason}
              </p>
            ) : retryPrompt && onRetry ? (
              <button
                type="button"
                onClick={() => onRetry(retryPrompt)}
                className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.06] px-3 text-[11px] font-semibold text-white transition hover:border-[#FF6B24]/50 hover:text-[#FF8A3D]"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Retry message
              </button>
            ) : null}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-[#81787B]">
          <time>{timestamp}</time>
          {interrupted && (
            <span className="text-[#D6A45B]">· Stopped</span>
          )}
          {hasTimingFooter && !isStreaming && (
            <span
              title="Client-observed streaming timings (includes network and backend RTT)"
              className="font-mono text-[10px] tabular-nums text-[#81787B]/90"
            >
              {timings?.totalMs !== undefined
                ? `· ${(timings.totalMs / 1000).toFixed(1)}s`
                : ""}
              {timings?.firstDeltaMs !== undefined
                ? ` (first token ${(timings.firstDeltaMs / 1000).toFixed(1)}s)`
                : ""}
            </span>
          )}
        </div>
      </div>
    </motion.div>
  );
}
