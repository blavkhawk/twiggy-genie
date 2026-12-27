"use client";

import Link from "next/link";
import { useState } from "react";
import {
  AlertTriangle,
  Check,
  Clock,
  Flame,
  Loader2,
  Plus,
  Leaf,
  Star,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { useCart } from "@/components/providers/CartProvider";
import type { DishItem } from "@/types/commerce";

interface DishCardProps {
  dish: DishItem;
  restaurantIsOpen?: boolean;
}

const VEG_STYLE: Record<string, { label: string; className: string }> = {
  veg: {
    label: "Veg",
    className: "border-[#39B878]/40 bg-[#39B878]/12 text-[#39B878]",
  },
  egg: {
    label: "Egg",
    className: "border-[#D6A45B]/45 bg-[#D6A45B]/12 text-[#D6A45B]",
  },
  nonveg: {
    label: "Non-veg",
    className: "border-red-400/40 bg-red-500/12 text-red-300",
  },
};

function formatPrice(value: string | number): string {
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return Number.isInteger(num) ? `₹${num}` : `₹${num.toFixed(2)}`;
}

export function DishCard({ dish, restaurantIsOpen = true }: DishCardProps) {
  const { user } = useAuth();
  const { cart, addItem, mutating } = useCart();
  const [adding, setAdding] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [justAdded, setJustAdded] = useState(false);

  const existingLine = cart?.items.find((i) => i.dish_id === dish.id);
  const vegKey = dish.veg_type.toLowerCase();
  const vegBadge = VEG_STYLE[vegKey] || {
    label: dish.veg_type,
    className: "border-white/15 bg-white/[0.04] text-[#B5ADB0]",
  };

  const handleAdd = async () => {
    setLocalError(null);
    setJustAdded(false);
    setAdding(true);
    try {
      const result = await addItem(dish.id, 1);
      if (!result.ok) {
        setLocalError(result.error || "Could not add dish to cart.");
        return;
      }
      setJustAdded(true);
      setTimeout(() => setJustAdded(false), 1800);
    } finally {
      setAdding(false);
    }
  };

  return (
    <article className="flex h-full flex-col gap-3 rounded-2xl border border-white/[0.08] bg-[#111010] p-5 transition hover:border-[#FF6B24]/35">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold tracking-wider uppercase ${vegBadge.className}`}
            >
              {vegBadge.label}
            </span>
            {dish.jain_friendly && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[#39B878]/35 bg-[#39B878]/10 px-2 py-0.5 text-[10px] font-semibold text-[#9EE2BF]">
                <Leaf className="h-2.5 w-2.5" aria-hidden="true" />
                Jain-friendly
              </span>
            )}
            <span className="rounded bg-white/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-[#81787B]">
              {dish.id}
            </span>
          </div>

          <h3 className="font-heading text-base font-bold text-white sm:text-lg">
            {dish.name}
          </h3>
        </div>

        <span className="font-heading shrink-0 text-lg font-bold tabular-nums text-[#FF8A3D]">
          {formatPrice(dish.price)}
        </span>
      </div>

      {/* Key dish attributes (preserves spice_level === 0 cleanly) */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-[#B5ADB0]">
        <span className="inline-flex items-center gap-1">
          <Flame
            className={`h-3.5 w-3.5 ${
              dish.spice_level === 0 ? "text-[#81787B]" : "text-[#FF6B24]"
            }`}
            aria-hidden="true"
          />
          {dish.spice_level === 0
            ? "Spice: 0/5 (none)"
            : `Spice: ${dish.spice_level}/5`}
        </span>

        <span className="inline-flex items-center gap-1">
          <Clock className="h-3.5 w-3.5 text-[#39B878]" aria-hidden="true" />
          {dish.prep_minutes} min prep
        </span>

        {dish.rating !== null && (
          <span className="inline-flex items-center gap-1">
            <Star
              className="h-3.5 w-3.5 fill-[#D6A45B] text-[#D6A45B]"
              aria-hidden="true"
            />
            {dish.rating.toFixed(1)}
          </span>
        )}
      </div>

      {/* Allergen status (independent from dietary/Jain badges) */}
      <div className="mt-auto space-y-3 border-t border-white/[0.06] pt-3">
        {dish.allergens.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-medium text-[#81787B]">
              Listed allergens:
            </span>
            {dish.allergens.map((allergen) => (
              <span
                key={allergen}
                className="rounded-full border border-[#D6A45B]/40 bg-[#D6A45B]/12 px-2 py-0.5 text-[11px] font-medium capitalize text-[#D6A45B]"
              >
                {allergen.replace("_", " ")}
              </span>
            ))}
          </div>
        ) : (
          <div className="flex items-start gap-2 rounded-xl border border-[#D6A45B]/30 bg-[#D6A45B]/[0.08] px-3 py-2 text-[11px] leading-relaxed text-[#EED5AC]">
            <AlertTriangle
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#D6A45B]"
              aria-hidden="true"
            />
            <p>
              Allergen metadata not listed —{" "}
              <strong className="font-semibold">
                not medically verified allergen-free.
              </strong>
            </p>
          </div>
        )}

        <div className="flex items-center justify-between gap-3">
          {existingLine ? (
            <span className="text-xs font-medium text-[#39B878]">
              {existingLine.quantity} in cart
            </span>
          ) : (
            <span className="text-[11px] text-[#81787B]">
              {restaurantIsOpen ? "Available to order" : "Restaurant closed"}
            </span>
          )}

          {!user ? (
            <Link
              href={`/login?next=/restaurants/${encodeURIComponent(dish.restaurant_id)}`}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.04] px-3.5 text-xs font-semibold text-white transition hover:border-[#FF6B24]/50 hover:text-[#FF8A3D]"
            >
              Sign in to add
            </Link>
          ) : (
            <button
              type="button"
              disabled={!restaurantIsOpen || adding || mutating}
              onClick={handleAdd}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-4 text-xs font-semibold text-[#080808] shadow-sm transition hover:brightness-110 disabled:cursor-not-allowed disabled:border disabled:border-white/10 disabled:bg-[#1E1A1B] disabled:bg-none disabled:text-[#81787B] disabled:shadow-none"
            >
              {adding ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  Adding...
                </>
              ) : justAdded ? (
                <>
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  Added
                </>
              ) : (
                <>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  Add to Cart
                </>
              )}
            </button>
          )}
        </div>

        {localError && (
          <p role="alert" className="text-xs font-medium text-red-400">
            {localError}
          </p>
        )}
      </div>
    </article>
  );
}
