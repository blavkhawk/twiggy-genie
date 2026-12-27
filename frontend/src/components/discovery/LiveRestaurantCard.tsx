import Link from "next/link";
import { ArrowUpRight, Clock, Leaf, MapPin, Star, Utensils } from "lucide-react";
import type { RestaurantSummary } from "@/types/commerce";

interface LiveRestaurantCardProps {
  restaurant: RestaurantSummary;
  /** Preserves query string so returning from detail restores filters cleanly. */
  backQuery?: string;
}

function priceBandLabel(band: number): string {
  return "₹".repeat(Math.min(3, Math.max(1, band)));
}

export function LiveRestaurantCard({
  restaurant,
  backQuery = "",
}: LiveRestaurantCardProps) {
  const detailHref = backQuery
    ? `/restaurants/${encodeURIComponent(restaurant.id)}?${backQuery}`
    : `/restaurants/${encodeURIComponent(restaurant.id)}`;

  return (
    <article className="group flex h-full flex-col overflow-hidden rounded-3xl border border-white/[0.08] bg-[#111010] transition-all duration-300 hover:-translate-y-0.5 hover:border-[#FF6B24]/40 hover:shadow-[0_20px_44px_-22px_rgba(255,107,36,0.28)]">
      {/* Editorial dark architectural header (no fabricated stock photo) */}
      <div
        className={`relative flex items-start justify-between gap-3 border-b border-white/[0.06] px-5 pt-5 pb-4 ${
          restaurant.is_open
            ? "bg-gradient-to-br from-[#390D12]/55 via-[#181213] to-[#111010]"
            : "bg-gradient-to-br from-[#1C191A] via-[#131112] to-[#111010]"
        }`}
      >
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border border-white/10 bg-[#080808]/65 text-[#FF8A3D]">
            <Utensils className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-[#FF8A3D]">
              {restaurant.cuisine}
            </p>
            <p className="inline-flex items-center gap-1 truncate text-[11px] text-[#B5ADB0]">
              <MapPin className="h-3 w-3 shrink-0 text-[#81787B]" aria-hidden="true" />
              {restaurant.city}
            </p>
          </div>
        </div>

        <span
          className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold tracking-wider uppercase ${
            restaurant.is_open
              ? "border-[#39B878]/40 bg-[#39B878]/12 text-[#39B878]"
              : "border-red-400/35 bg-red-500/12 text-red-300"
          }`}
        >
          {restaurant.is_open ? "Open" : "Closed"}
        </span>
      </div>

      <div className="flex flex-1 flex-col gap-4 p-5">
        <div className="space-y-2">
          <div className="flex items-start justify-between gap-3">
            <h2 className="font-heading text-lg font-bold text-white transition-colors group-hover:text-[#FF8A3D]">
              {restaurant.name}
            </h2>
            {restaurant.rating !== null && (
              <span
                aria-label={`Rated ${restaurant.rating.toFixed(1)} out of 5`}
                className="inline-flex shrink-0 items-center gap-1 rounded-full border border-white/12 bg-white/[0.04] px-2.5 py-0.5 text-xs font-semibold tabular-nums text-white"
              >
                <Star
                  className="h-3 w-3 fill-[#D6A45B] text-[#D6A45B]"
                  aria-hidden="true"
                />
                {restaurant.rating.toFixed(1)}
              </span>
            )}
          </div>

          {restaurant.description && (
            <p className="line-clamp-2 text-xs leading-relaxed text-[#81787B]">
              {restaurant.description}
            </p>
          )}
        </div>

        {/* Metadata pills */}
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="rounded-full border border-[#D6A45B]/30 bg-[#D6A45B]/10 px-2.5 py-0.5 font-semibold text-[#D6A45B]">
            {priceBandLabel(restaurant.price_band)}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-0.5 tabular-nums text-[#B5ADB0]">
            <Clock className="h-3 w-3 text-[#39B878]" aria-hidden="true" />~
            {restaurant.eta.estimated_eta_mins} min est.
          </span>
          {restaurant.is_pure_veg ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#39B878]/35 bg-[#39B878]/10 px-2.5 py-0.5 font-medium text-[#39B878]">
              <Leaf className="h-3 w-3" aria-hidden="true" />
              Pure Veg
            </span>
          ) : restaurant.has_veg_options ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#39B878]/25 bg-[#39B878]/[0.07] px-2.5 py-0.5 font-medium text-[#9EE2BF]">
              <Leaf className="h-3 w-3" aria-hidden="true" />
              Veg Options
            </span>
          ) : null}
        </div>

        <div className="mt-auto flex items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
          <span className="text-[11px] text-[#81787B]">
            {restaurant.open_hours || "Hours unlisted"}
          </span>

          <Link
            href={detailHref}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/15 bg-white/[0.04] px-3.5 text-xs font-semibold text-white transition hover:border-[#FF6B24]/55 hover:bg-[#FF6B24]/15 hover:text-[#FF8A3D]"
          >
            View Menu
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </article>
  );
}
