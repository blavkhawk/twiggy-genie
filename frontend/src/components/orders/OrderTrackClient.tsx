"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Loader2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import type { OrderCancelResponse, OrderTrackResponse } from "@/types/commerce";

interface OrderTrackClientProps {
  orderId: string;
}

export function OrderTrackClient({ orderId }: OrderTrackClientProps) {
  const [reloadNonce, setReloadNonce] = useState(0);
  const [confirmingCancel, setConfirmingCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelNotice, setCancelNotice] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const requestKey = `${orderId}#${reloadNonce}`;
  const [state, setState] = useState<{
    key: string;
    data: OrderTrackResponse | null;
    error: string | null;
  }>({ key: "", data: null, error: null });

  const loading = state.key !== requestKey;
  const data = loading ? null : state.data;
  const error = loading ? null : state.error;

  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/orders/${encodeURIComponent(orderId)}/track`, {
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    })
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(
            (body && typeof body.error === "string" && body.error) ||
              "Could not load order tracking."
          );
        }
        return body as OrderTrackResponse;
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
              : "Could not load order tracking.",
        });
      });

    return () => controller.abort();
  }, [orderId, requestKey]);

  const handleCancelOrder = async () => {
    setCancelling(true);
    setCancelNotice(null);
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
        setCancelNotice({
          type: "error",
          text:
            body && "error" in body && typeof body.error === "string"
              ? body.error
              : "This order cannot be cancelled in its current status.",
        });
        setConfirmingCancel(false);
        setReloadNonce((n) => n + 1);
        return;
      }

      const result = body as OrderCancelResponse;
      setCancelNotice({
        type: "success",
        text: `${result.message} ${result.refund_note}`,
      });
      setConfirmingCancel(false);
      setReloadNonce((n) => n + 1);
    } catch {
      setCancelNotice({
        type: "error",
        text: "Network error while cancelling order. Please try again.",
      });
    } finally {
      setCancelling(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/orders"
            className="inline-flex min-h-10 items-center gap-2 rounded-full border border-white/12 bg-white/[0.03] px-4 text-sm font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            All Orders
          </Link>
          <Link
            href="/chat"
            className="inline-flex min-h-10 items-center rounded-full border border-white/12 bg-white/[0.03] px-4 text-sm font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-white"
          >
            Workspace
          </Link>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => setReloadNonce((n) => n + 1)}
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh Status
        </Button>
      </div>

      {cancelNotice && (
        <div
          role={cancelNotice.type === "error" ? "alert" : "status"}
          className={`flex items-start gap-2.5 rounded-2xl border p-4 text-xs leading-relaxed ${
            cancelNotice.type === "error"
              ? "border-red-500/40 bg-red-500/10 text-red-200"
              : "border-[#39B878]/40 bg-[#39B878]/10 text-[#C9F5DD]"
          }`}
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <p>{cancelNotice.text}</p>
        </div>
      )}

      {loading ? (
        <div className="h-64 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
      ) : error || !data ? (
        <div
          role="alert"
          className="glass-surface flex flex-col items-center gap-3 rounded-3xl px-6 py-12 text-center"
        >
          <AlertCircle className="h-8 w-8 text-red-400" aria-hidden="true" />
          <h1 className="font-heading text-2xl font-bold text-white">
            {error || "Order not found"}
          </h1>
          <Button href="/restaurants" variant="primary" size="sm">
            Explore Restaurants
          </Button>
        </div>
      ) : (
        <>
          <section className="glass-surface rounded-3xl p-6 sm:p-8">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-xs font-semibold tracking-[0.18em] text-[#D6A45B] uppercase">
                  Order Tracking
                </p>
                <h1 className="font-heading mt-1 text-2xl font-bold text-white sm:text-3xl">
                  {data.restaurant.name}
                </h1>
                <p className="mt-1 break-all font-mono text-xs text-[#81787B]">
                  Order ID: {data.order_id}
                </p>
              </div>
              <span
                aria-live="polite"
                className="rounded-full border border-[#39B878]/40 bg-[#39B878]/12 px-3.5 py-1 text-xs font-bold tracking-wider text-[#39B878] uppercase"
              >
                {data.status}
              </span>
            </div>

            <div className="mt-5 flex flex-wrap gap-3 text-xs text-[#B5ADB0]">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-[#0B0A0A] px-3 py-1 tabular-nums">
                <Clock className="h-3.5 w-3.5 text-[#FF8A3D]" aria-hidden="true" />
                Est. remaining: {data.eta.remaining_estimated_mins} min
              </span>
              <span className="rounded-full border border-white/10 bg-[#0B0A0A] px-3 py-1 font-semibold tabular-nums text-white">
                Total: ₹{Number(data.total).toFixed(2)}
              </span>
            </div>

            {data.is_simulated && (
              <p className="mt-4 rounded-xl border border-[#D6A45B]/30 bg-[#D6A45B]/[0.08] px-3.5 py-2.5 text-xs text-[#EED5AC]">
                {data.simulation_note}
              </p>
            )}

            {data.is_cancellable && (
              <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-white/[0.06] pt-4">
                {!confirmingCancel ? (
                  <button
                    type="button"
                    onClick={() => setConfirmingCancel(true)}
                    className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-red-400/35 bg-red-500/[0.08] px-4 text-xs font-semibold text-red-200 transition hover:border-red-400/60 hover:bg-red-500/15"
                  >
                    <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                    Cancel Order
                  </button>
                ) : (
                  <>
                    <span className="text-xs text-red-200">
                      Cancel this order?
                    </span>
                    <button
                      type="button"
                      disabled={cancelling}
                      onClick={() => void handleCancelOrder()}
                      className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-red-400/60 bg-red-500/20 px-4 text-xs font-semibold text-red-100 transition hover:bg-red-500/30 disabled:opacity-50"
                    >
                      {cancelling ? (
                        <>
                          <Loader2
                            className="h-3.5 w-3.5 animate-spin"
                            aria-hidden="true"
                          />
                          Cancelling...
                        </>
                      ) : (
                        "Yes, Cancel Order"
                      )}
                    </button>
                    <button
                      type="button"
                      disabled={cancelling}
                      onClick={() => setConfirmingCancel(false)}
                      className="inline-flex min-h-9 items-center rounded-full border border-white/15 px-3.5 text-xs font-medium text-[#B5ADB0] transition hover:text-white disabled:opacity-50"
                    >
                      Keep Order
                    </button>
                  </>
                )}
              </div>
            )}
          </section>

          <section className="glass-surface rounded-3xl p-6">
            <h2 className="font-heading text-lg font-bold text-white">
              Status History
            </h2>
            <ol className="mt-4 space-y-3">
              {data.status_history.map((event) => (
                <li
                  key={event.id}
                  className="flex items-center justify-between gap-3 rounded-2xl border border-white/[0.06] bg-[#0B0A0A] px-4 py-3 text-xs"
                >
                  <span className="inline-flex items-center gap-2 font-semibold text-white">
                    <CheckCircle2
                      className="h-4 w-4 text-[#39B878]"
                      aria-hidden="true"
                    />
                    {event.new_status}
                  </span>
                  <time className="text-[#81787B]">
                    {new Date(event.changed_at).toLocaleString()}
                  </time>
                </li>
              ))}
            </ol>
          </section>

          <section className="glass-surface rounded-3xl p-6">
            <h2 className="font-heading text-lg font-bold text-white">Items</h2>
            <ul className="mt-4 space-y-2.5 text-sm">
              {data.items.map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-3 border-b border-white/[0.05] pb-2.5 last:border-0"
                >
                  <span className="text-[#E6E0E2]">
                    {item.quantity} × {item.dish_name}
                  </span>
                  <span className="font-semibold tabular-nums text-[#FF8A3D]">
                    ₹{Number(item.total_price).toFixed(2)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
