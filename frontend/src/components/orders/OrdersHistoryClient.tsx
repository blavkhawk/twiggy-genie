"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Compass,
  Loader2,
  Package,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import type { OrderCancelResponse, OrderListResponse } from "@/types/commerce";

const PAGE_SIZE = 10;
const CANCELLABLE_STATUSES = new Set(["PLACED", "ACCEPTED"]);

const STATUS_STYLE: Record<string, string> = {
  PLACED: "border-[#FF6B24]/45 bg-[#FF6B24]/12 text-[#FF8A3D]",
  ACCEPTED: "border-[#D6A45B]/45 bg-[#D6A45B]/12 text-[#D6A45B]",
  PREPARING: "border-[#D6A45B]/45 bg-[#D6A45B]/12 text-[#EED5AC]",
  OUT_FOR_DELIVERY: "border-[#39B878]/40 bg-[#39B878]/10 text-[#9EE2BF]",
  DELIVERED: "border-[#39B878]/45 bg-[#39B878]/15 text-[#39B878]",
  CANCELLED: "border-red-400/40 bg-red-500/12 text-red-300",
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatInr(value: string | number): string {
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return `₹${num.toFixed(2)}`;
}

export function OrdersHistoryClient() {
  const [offset, setOffset] = useState(0);
  const [reloadNonce, setReloadNonce] = useState(0);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [confirmCancelId, setConfirmCancelId] = useState<string | null>(null);
  const [actionFeedback, setActionFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const requestKey = `${offset}#${reloadNonce}`;
  const [state, setState] = useState<{
    key: string;
    data: OrderListResponse | null;
    error: string | null;
  }>({ key: "", data: null, error: null });

  const loading = state.key !== requestKey;
  const data = loading ? null : state.data;
  const error = loading ? null : state.error;

  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/orders?limit=${PAGE_SIZE}&offset=${offset}`, {
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    })
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(
            (body && typeof body.error === "string" && body.error) ||
              "Could not load your orders right now."
          );
        }
        return body as OrderListResponse;
      })
      .then((json) => {
        if (!controller.signal.aborted) {
          setState({ key: requestKey, data: json, error: null });
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setState({
          key: requestKey,
          data: null,
          error:
            err instanceof Error
              ? err.message
              : "Could not load your orders right now.",
        });
      });

    return () => controller.abort();
  }, [offset, requestKey]);

  const handleCancelOrder = async (orderId: string) => {
    setCancellingId(orderId);
    setActionFeedback(null);
    try {
      const res = await fetch(
        `/api/orders/${encodeURIComponent(orderId)}/cancel`,
        {
          method: "POST",
          credentials: "same-origin",
        }
      );
      const body = (await res.json().catch(() => null)) as
        | OrderCancelResponse
        | { error?: string }
        | null;

      if (!res.ok) {
        const message =
          body && "error" in body && typeof body.error === "string"
            ? body.error
            : "This order can no longer be cancelled.";
        setActionFeedback({ type: "error", text: message });
        setConfirmCancelId(null);
        setReloadNonce((n) => n + 1);
        return;
      }

      const cancelResult = body as OrderCancelResponse;
      setActionFeedback({
        type: "success",
        text: `${cancelResult.message} ${cancelResult.refund_note}`,
      });
      setConfirmCancelId(null);
      setReloadNonce((n) => n + 1);
    } catch {
      setActionFeedback({
        type: "error",
        text: "Network error while cancelling your order. Please try again.",
      });
    } finally {
      setCancellingId(null);
    }
  };

  const total = data?.total ?? 0;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            href="/chat"
            className="inline-flex min-h-10 items-center gap-2 rounded-full border border-white/12 bg-white/[0.03] px-4 text-sm font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Workspace
          </Link>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => {
            setActionFeedback(null);
            setReloadNonce((n) => n + 1);
          }}
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh Orders
        </Button>
      </div>

      <header className="space-y-2">
        <p className="text-xs font-semibold tracking-[0.18em] text-[#D6A45B] uppercase">
          Order History
        </p>
        <div className="flex flex-wrap items-end justify-between gap-2">
          <h1 className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Your Orders
          </h1>
          <p className="text-xs text-[#B5ADB0]" aria-live="polite">
            {loading
              ? "Loading order history..."
              : error
                ? "Unable to load orders"
                : `${total} ${total === 1 ? "order" : "orders"}`}
          </p>
        </div>
        <p className="text-sm text-[#81787B]">
          Only your own authenticated orders are shown. Simulated lifecycle
          statuses advance deterministically over time; cancellation is allowed
          in PLACED or ACCEPTED states only.
        </p>
      </header>

      {actionFeedback && (
        <div
          role={actionFeedback.type === "error" ? "alert" : "status"}
          className={`flex items-start gap-2.5 rounded-2xl border p-4 text-xs leading-relaxed ${
            actionFeedback.type === "error"
              ? "border-red-500/40 bg-red-500/10 text-red-200"
              : "border-[#39B878]/40 bg-[#39B878]/10 text-[#C9F5DD]"
          }`}
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <p>{actionFeedback.text}</p>
        </div>
      )}

      {loading ? (
        <div className="space-y-4" aria-label="Loading orders">
          {Array.from({ length: 3 }).map((_, i) => (
            <div
              key={i}
              className="h-36 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010] motion-reduce:animate-none"
            />
          ))}
        </div>
      ) : error ? (
        <div
          role="alert"
          className="glass-surface flex flex-col items-center gap-4 rounded-3xl px-6 py-12 text-center"
        >
          <AlertCircle className="h-8 w-8 text-red-400" aria-hidden="true" />
          <div className="space-y-1">
            <h2 className="font-heading text-xl font-bold text-white">
              Could not load your orders
            </h2>
            <p className="text-sm text-[#B5ADB0]">{error}</p>
          </div>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => setReloadNonce((n) => n + 1)}
          >
            Retry
          </Button>
        </div>
      ) : data && data.items.length === 0 ? (
        <div className="glass-surface flex flex-col items-center gap-4 rounded-3xl px-6 py-14 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[#FF6B24]/25 bg-[#390D12]/45 text-[#FF8A3D]">
            <Package className="h-6 w-6" aria-hidden="true" />
          </span>
          <div className="space-y-1.5">
            <h2 className="font-heading text-2xl font-bold text-white">
              No orders yet
            </h2>
            <p className="max-w-md text-sm leading-relaxed text-[#B5ADB0]">
              Once you preview, explicitly confirm, and place an order, it will
              appear here with live simulated tracking.
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-3 pt-1">
            <Button href="/chat" variant="primary" size="sm">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Chat with Genie
            </Button>
            <Button href="/restaurants" variant="secondary" size="sm">
              <Compass className="h-3.5 w-3.5" aria-hidden="true" />
              Explore Restaurants
            </Button>
          </div>
        </div>
      ) : (
        <>
          <ul className="space-y-4">
            {data?.items.map((order) => {
              const badgeClass =
                STATUS_STYLE[order.status.toUpperCase()] ??
                "border-white/15 bg-white/[0.04] text-[#B5ADB0]";
              const mayCancel = CANCELLABLE_STATUSES.has(
                order.status.toUpperCase()
              );
              const isConfirming = confirmCancelId === order.id;
              const isCancelling = cancellingId === order.id;

              return (
                <li
                  key={order.id}
                  className="glass-surface rounded-3xl p-5 transition hover:border-[#FF6B24]/30 sm:p-6"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="font-heading text-lg font-bold text-white sm:text-xl">
                          {order.restaurant.name}
                        </h2>
                        <span className="text-xs text-[#81787B]">
                          · {order.restaurant.city}
                        </span>
                      </div>
                      <p className="break-all font-mono text-[11px] text-[#81787B]">
                        Order ID: {order.id}
                      </p>
                      <p className="text-xs text-[#B5ADB0]">
                        Placed {formatDate(order.created_at)} ·{" "}
                        {order.total_quantity}{" "}
                        {order.total_quantity === 1 ? "item" : "items"}
                      </p>
                    </div>

                    <div className="flex flex-col items-end gap-2">
                      <span
                        className={`rounded-full border px-3 py-0.5 text-[11px] font-semibold tracking-wider uppercase ${badgeClass}`}
                      >
                        {order.status.replaceAll("_", " ")}
                      </span>
                      <span className="font-heading text-lg font-bold tabular-nums text-[#FF8A3D]">
                        {formatInr(order.total)}
                      </span>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
                    <Link
                      href={`/orders/${encodeURIComponent(order.id)}`}
                      className="inline-flex min-h-9 items-center gap-1.5 rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-4 text-xs font-semibold text-[#080808] transition hover:brightness-110"
                    >
                      View Details / Track Order
                    </Link>

                    {mayCancel && !isConfirming && (
                      <button
                        type="button"
                        disabled={Boolean(cancellingId)}
                        onClick={() => setConfirmCancelId(order.id)}
                        className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-red-400/35 bg-red-500/[0.08] px-3.5 text-xs font-semibold text-red-200 transition hover:border-red-400/60 hover:bg-red-500/15 disabled:opacity-45"
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Cancel Order
                      </button>
                    )}

                    {mayCancel && isConfirming && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs text-red-200">
                          Confirm cancellation?
                        </span>
                        <button
                          type="button"
                          disabled={isCancelling}
                          onClick={() => void handleCancelOrder(order.id)}
                          className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-red-400/60 bg-red-500/20 px-3 text-xs font-semibold text-red-100 transition hover:bg-red-500/30 disabled:opacity-50"
                        >
                          {isCancelling ? (
                            <>
                              <Loader2
                                className="h-3 w-3 animate-spin"
                                aria-hidden="true"
                              />
                              Cancelling...
                            </>
                          ) : (
                            "Yes, Cancel"
                          )}
                        </button>
                        <button
                          type="button"
                          disabled={isCancelling}
                          onClick={() => setConfirmCancelId(null)}
                          className="inline-flex min-h-8 items-center rounded-full border border-white/15 px-3 text-xs font-medium text-[#B5ADB0] transition hover:text-white disabled:opacity-50"
                        >
                          Keep
                        </button>
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>

          {total > PAGE_SIZE && (
            <nav
              aria-label="Orders pagination"
              className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] pt-5"
            >
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={offset <= 0}
                onClick={() =>
                  setOffset((prev) => Math.max(0, prev - PAGE_SIZE))
                }
              >
                <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                Previous
              </Button>
              <span className="text-xs text-[#B5ADB0]">
                Page {Math.floor(offset / PAGE_SIZE) + 1} of{" "}
                {Math.ceil(total / PAGE_SIZE)}
              </span>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              >
                Next
                <ChevronRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </nav>
          )}
        </>
      )}
    </div>
  );
}
