"use client";

import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Minus,
  Plus,
  ShoppingCart,
  Trash2,
  X,
} from "lucide-react";
import { CartEmptyState } from "@/components/workspace/CartEmptyState";
import { OrderProgress } from "@/components/workspace/OrderProgress";
import { useCart } from "@/components/providers/CartProvider";
import { Button } from "@/components/ui/Button";

interface SmartOrderPanelProps {
  onClose?: () => void;
  showCloseButton?: boolean;
}

const MAX_ITEM_QUANTITY = 20;

function formatInr(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return `₹${num.toFixed(2)}`;
}

function formatExpiry(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function SmartOrderPanel({
  onClose,
  showCloseButton = false,
}: SmartOrderPanelProps) {
  const {
    cart,
    itemCount,
    loading,
    mutating,
    error,
    preview,
    confirmationInfo,
    placedOrder,
    stage,
    updateQuantity,
    removeItem,
    clearAllItems,
    requestPreview,
    cancelPreview,
    approveAndPlace,
    dismissPlacedOrder,
  } = useCart();

  const items = cart?.items ?? [];
  const hasItems = items.length > 0;
  const activeStepIndex =
    stage === "placed"
      ? 4
      : stage === "preview" || stage === "awaiting_additional"
        ? 3
        : hasItems
          ? 2
          : null;

  const stageMeta =
    stage === "placed"
      ? {
          label: "5 · Placed",
          className:
            "border-[#39B878]/45 bg-[#39B878]/12 text-[#39B878]",
        }
      : stage === "awaiting_additional"
        ? {
            label: "4 · High-Value Approval",
            className:
              "border-[#FF6B24]/60 bg-[#390D12]/80 text-[#FF8A3D]",
          }
        : stage === "preview" && preview?.requires_additional_confirmation
          ? {
              label: "3 · Confirm Step 1/2",
              className:
                "border-[#FF6B24]/45 bg-[#FF6B24]/15 text-[#FF8A3D]",
            }
          : stage === "preview"
            ? {
                label: "2 · Order Preview",
                className:
                  "border-[#D6A45B]/45 bg-[#D6A45B]/12 text-[#D6A45B]",
              }
            : {
                label: hasItems ? "1 · Editing Cart" : "Cart Empty",
                className:
                  "border-white/10 bg-white/[0.04] text-[#B5ADB0]",
              };

  return (
    <aside
      aria-label="Smart Order Panel"
      className="flex h-full flex-col border-l border-white/[0.07] bg-[#0D0B0C]"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl border border-white/10 bg-[#181314] text-[#FF8A3D]">
            <ShoppingCart className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="font-heading text-sm font-bold text-white">
              Your Cart
            </h2>
            <p className="text-[11px] text-[#81787B]">
              {itemCount} {itemCount === 1 ? "item" : "items"}
              {cart?.restaurant ? ` · ${cart.restaurant.name}` : ""}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {hasItems && stage === "editing" && (
            <button
              type="button"
              disabled={mutating}
              onClick={() => void clearAllItems()}
              className="text-[11px] font-medium text-[#81787B] transition hover:text-red-300 disabled:opacity-40"
            >
              Clear
            </button>
          )}
          {showCloseButton && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close cart panel"
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-white"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Clear 5-stage indicator strip (Editing / Preview / Confirm / High-Value / Placed) */}
      <div className="flex items-center justify-between border-b border-white/[0.05] bg-[#0B0A0A]/80 px-5 py-2">
        <span className="text-[10px] font-medium tracking-[0.14em] text-[#81787B] uppercase">
          Order Stage
        </span>
        <span
          className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${stageMeta.className}`}
        >
          {stageMeta.label}
        </span>
      </div>

      {/* Scrollable body */}
      <div className="workspace-scroll min-h-0 flex-1 space-y-5 overflow-x-hidden overflow-y-auto px-5 py-5">
        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-200"
          >
            <AlertCircle
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400"
              aria-hidden="true"
            />
            <p>{error}</p>
          </div>
        )}

        {/* Order placed success state */}
        {stage === "placed" && placedOrder && (
          <div
            role="status"
            className="space-y-3 rounded-2xl border border-[#39B878]/40 bg-[#39B878]/10 p-4"
          >
            <div className="flex items-center gap-2 text-[#39B878]">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              <h3 className="font-heading text-base font-bold text-white">
                Order Placed
              </h3>
            </div>
            <p className="text-xs leading-relaxed text-[#C9F5DD]">
              Status: <strong className="font-semibold">{placedOrder.status}</strong>{" "}
              · Total:{" "}
              <strong className="font-semibold">
                {formatInr(placedOrder.total)}
              </strong>
            </p>
            <p className="break-all rounded-lg bg-black/30 px-2.5 py-1.5 font-mono text-[10px] text-[#B5ADB0]">
              ID: {placedOrder.id}
            </p>
            <div className="flex flex-col gap-2 pt-1">
              <Link
                href={`/orders/${encodeURIComponent(placedOrder.id)}`}
                onClick={onClose}
                className="inline-flex min-h-9 items-center justify-center rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-4 text-xs font-semibold text-[#080808] transition hover:brightness-110"
              >
                Track Order
              </Link>
              <button
                type="button"
                onClick={dismissPlacedOrder}
                className="text-xs font-medium text-[#B5ADB0] transition hover:text-white"
              >
                Done
              </button>
            </div>
          </div>
        )}

        {/* Active preview / high-value confirmation banner */}
        {(stage === "preview" || stage === "awaiting_additional") && preview && (
          <div
            className={`space-y-2.5 rounded-2xl border p-4 text-xs ${
              stage === "awaiting_additional" ||
              preview.requires_additional_confirmation
                ? "border-[#FF6B24]/55 bg-[#390D12]/55"
                : "border-[#D6A45B]/45 bg-[#D6A45B]/10"
            }`}
          >
            <p className="text-[10px] font-semibold tracking-[0.16em] text-[#FF8A3D] uppercase">
              {stage === "awaiting_additional"
                ? "Step 2 of 2 · High-Value Approval Required"
                : preview.requires_additional_confirmation
                  ? "Step 1 of 2 · Order Preview (> ₹2,000)"
                  : "Order Preview · Awaiting Confirmation"}
            </p>
            <p className="leading-relaxed text-[#E6E0E2]">
              {stage === "awaiting_additional" && confirmationInfo?.message
                ? confirmationInfo.message
                : preview.requires_additional_confirmation
                  ? `This order exceeds ${formatInr(preview.high_value_threshold)} and requires a separate second approval before placement.`
                  : "Review your authoritative order summary below and explicitly confirm to place."}
            </p>
            <p className="text-[11px] text-[#B5ADB0]">
              Expires around {formatExpiry(preview.confirmation_expires_at)} ·
              Cart v{preview.cart_version}
            </p>
          </div>
        )}

        {/* Loading / Empty / Items */}
        {loading && !cart ? (
          <div className="space-y-3">
            <div className="h-20 animate-pulse rounded-2xl bg-white/[0.04]" />
            <div className="h-20 animate-pulse rounded-2xl bg-white/[0.04]" />
          </div>
        ) : !hasItems ? (
          stage !== "placed" ? <CartEmptyState /> : null
        ) : (
          <ul className="space-y-3">
            {items.map((item) => (
              <li
                key={item.item_id}
                className="space-y-2.5 rounded-2xl border border-white/[0.08] bg-[#141213] p-3.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-white">
                      {item.dish_name}
                    </p>
                    <p className="text-[11px] text-[#81787B]">
                      {formatInr(item.unit_price)} each
                    </p>
                  </div>
                  <span className="shrink-0 text-xs font-bold tabular-nums text-[#FF8A3D]">
                    {formatInr(item.line_total)}
                  </span>
                </div>

                {item.allergens_unverified && (
                  <p className="flex items-start gap-1.5 text-[10px] leading-snug text-[#EED5AC]">
                    <AlertTriangle
                      className="mt-0.5 h-3 w-3 shrink-0 text-[#D6A45B]"
                      aria-hidden="true"
                    />
                    Allergen metadata unverified
                  </p>
                )}

                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <div className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-[#0B0A0A] p-0.5">
                    <button
                      type="button"
                      disabled={mutating || item.quantity <= 1}
                      aria-label={`Decrease quantity of ${item.dish_name}`}
                      onClick={() =>
                        void updateQuantity(item.item_id, item.quantity - 1)
                      }
                      className="inline-flex h-7 w-7 items-center justify-center rounded-full text-[#B5ADB0] transition hover:bg-white/[0.08] hover:text-white disabled:cursor-not-allowed disabled:opacity-35"
                    >
                      <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    <span className="min-w-6 text-center text-xs font-semibold text-white">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      disabled={mutating || item.quantity >= MAX_ITEM_QUANTITY}
                      aria-label={`Increase quantity of ${item.dish_name}`}
                      onClick={() =>
                        void updateQuantity(item.item_id, item.quantity + 1)
                      }
                      className="inline-flex h-7 w-7 items-center justify-center rounded-full text-[#B5ADB0] transition hover:bg-white/[0.08] hover:text-white disabled:cursor-not-allowed disabled:opacity-35"
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>

                  <button
                    type="button"
                    disabled={mutating}
                    aria-label={`Remove ${item.dish_name} from cart`}
                    onClick={() => void removeItem(item.item_id)}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[#81787B] transition hover:bg-red-500/12 hover:text-red-300 disabled:opacity-40"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {/* Authoritative backend order summary (no fabricated charges) */}
        <div className="space-y-2.5 border-t border-white/[0.07] pt-4">
          <h3 className="text-[11px] font-semibold tracking-[0.16em] text-[#81787B] uppercase">
            Order Summary
          </h3>
          <dl className="space-y-2 text-xs">
            <div className="flex items-center justify-between text-[#B5ADB0]">
              <dt>Item subtotal</dt>
              <dd className="tabular-nums">{preview ? formatInr(preview.subtotal) : hasItems ? formatInr(cart?.subtotal) : "—"}</dd>
            </div>
            <div className="flex items-center justify-between text-[#B5ADB0]">
              <dt>Remaining budget</dt>
              <dd className="tabular-nums">
                {preview
                  ? formatInr(preview.remaining_budget)
                  : cart
                    ? formatInr(cart.remaining_budget)
                    : "—"}
              </dd>
            </div>
            <div className="flex items-center justify-between border-t border-white/[0.06] pt-2 text-sm font-semibold text-white">
              <dt>Total</dt>
              <dd className="tabular-nums">
                {preview
                  ? formatInr(preview.total)
                  : hasItems
                    ? formatInr(cart?.subtotal)
                    : "—"}
              </dd>
            </div>
          </dl>
          <p className="text-[10px] leading-relaxed text-[#81787B]">
            {preview?.total_scope ||
              cart?.budget_scope ||
              "Pricing appears only from verified backend cart previews."}
          </p>
        </div>

        {/* Cart-level warnings */}
        {cart && cart.warnings.length > 0 && (
          <div className="space-y-1.5 rounded-2xl border border-[#D6A45B]/30 bg-[#D6A45B]/[0.07] p-3 text-[11px] text-[#EED5AC]">
            {cart.warnings.map((w, idx) => (
              <p key={idx} className="flex items-start gap-1.5">
                <AlertTriangle
                  className="mt-0.5 h-3 w-3 shrink-0 text-[#D6A45B]"
                  aria-hidden="true"
                />
                <span>{w}</span>
              </p>
            ))}
          </div>
        )}

        {/* Session order progress */}
        <div className="border-t border-white/[0.07] pt-4">
          <OrderProgress activeStepIndex={activeStepIndex} />
        </div>
      </div>

      {/* Action footer */}
      <div className="space-y-2 border-t border-white/[0.07] bg-[#0B0A0A] px-5 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {stage === "awaiting_additional" && preview ? (
          <>
            <Button
              type="button"
              variant="primary"
              size="md"
              disabled={mutating}
              onClick={() => void approveAndPlace(true)}
              className="w-full"
            >
              {mutating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Placing Order...
                </>
              ) : (
                "Approve High-Value & Place"
              )}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={mutating}
              onClick={cancelPreview}
              className="w-full"
            >
              Cancel Confirmation
            </Button>
          </>
        ) : stage === "preview" && preview ? (
          <>
            <Button
              type="button"
              variant="primary"
              size="md"
              disabled={mutating}
              onClick={() => void approveAndPlace(false)}
              className="w-full"
            >
              {mutating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Confirming...
                </>
              ) : preview.requires_additional_confirmation ? (
                "Confirm Step 1 of 2"
              ) : (
                "Confirm & Place Order"
              )}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={mutating}
              onClick={cancelPreview}
              className="w-full"
            >
              Back to Cart
            </Button>
          </>
        ) : (
          <>
            <Button
              type="button"
              variant="secondary"
              size="md"
              disabled={!hasItems || mutating}
              aria-disabled={!hasItems || mutating}
              onClick={() => void requestPreview()}
              className="w-full"
            >
              {mutating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Working...
                </>
              ) : (
                "Preview Order"
              )}
            </Button>
            <Button
              type="button"
              variant="primary"
              size="md"
              disabled
              aria-disabled="true"
              className="w-full"
            >
              Confirm Order
            </Button>
            <p className="text-center text-[10px] text-[#81787B]">
              {hasItems
                ? "Click Preview Order first to lock pricing before confirming."
                : "Add items and preview your order before confirming."}
            </p>
          </>
        )}
      </div>
    </aside>
  );
}
