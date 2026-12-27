"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  SlidersHorizontal,
  UtensilsCrossed,
} from "lucide-react";
import { LiveRestaurantCard } from "@/components/discovery/LiveRestaurantCard";
import { Button } from "@/components/ui/Button";
import {
  DATASET_CITIES,
  DATASET_CUISINES,
  type RestaurantListResponse,
  type RestaurantSortOption,
} from "@/types/commerce";

const PAGE_SIZE = 12;

export function RestaurantDiscoveryClient() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const city = searchParams.get("city") ?? "";
  const cuisine = searchParams.get("cuisine") ?? "";
  const vegOnly = searchParams.get("veg_only") === "true";
  const minRating = searchParams.get("min_rating") ?? "";
  const maxPriceBand = searchParams.get("max_price_band") ?? "";
  const sortBy = (searchParams.get("sort_by") as RestaurantSortOption) || "rating";
  const offset = Math.max(0, Number.parseInt(searchParams.get("offset") ?? "0", 10) || 0);

  const queryParams = new URLSearchParams();
  if (city) queryParams.set("city", city);
  if (cuisine) queryParams.set("cuisine", cuisine);
  if (vegOnly) queryParams.set("veg_only", "true");
  if (minRating) queryParams.set("min_rating", minRating);
  if (maxPriceBand) queryParams.set("max_price_band", maxPriceBand);
  if (sortBy) queryParams.set("sort_by", sortBy);
  queryParams.set("limit", String(PAGE_SIZE));
  queryParams.set("offset", String(offset));
  const queryString = queryParams.toString();

  const [reloadNonce, setReloadNonce] = useState(0);
  const requestKey = `${queryString}#${reloadNonce}`;
  const [fetchState, setFetchState] = useState<{
    key: string;
    data: RestaurantListResponse | null;
    error: string | null;
  }>({ key: "", data: null, error: null });

  const loading = fetchState.key !== requestKey;
  const data = loading ? null : fetchState.data;
  const error = loading ? null : fetchState.error;

  const updateParams = useCallback(
    (updates: Record<string, string | null>, resetOffset = true) => {
      const next = new URLSearchParams(searchParams.toString());
      for (const [key, val] of Object.entries(updates)) {
        if (!val) next.delete(key);
        else next.set(key, val);
      }
      if (resetOffset) next.delete("offset");
      const qs = next.toString();
      router.replace(qs ? `/restaurants?${qs}` : "/restaurants", { scroll: false });
    },
    [router, searchParams]
  );

  const resetFilters = () => {
    router.replace("/restaurants", { scroll: false });
  };

  useEffect(() => {
    const controller = new AbortController();

    fetch(`/api/restaurants?${queryString}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(
            (body && typeof body.error === "string" && body.error) ||
              "Could not load restaurants right now."
          );
        }
        return body as RestaurantListResponse;
      })
      .then((json) => {
        if (!controller.signal.aborted) {
          setFetchState({ key: requestKey, data: json, error: null });
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setFetchState({
          key: requestKey,
          data: null,
          error:
            err instanceof Error
              ? err.message
              : "Could not load restaurants right now.",
        });
      });

    return () => controller.abort();
  }, [queryString, requestKey]);

  const total = data?.total ?? 0;
  const shownFrom = total === 0 ? 0 : offset + 1;
  const shownTo = Math.min(offset + PAGE_SIZE, total);
  const currentQuery = searchParams.toString();
  const hasFilters = Boolean(
    city || cuisine || vegOnly || minRating || maxPriceBand || sortBy !== "rating"
  );

  return (
    <div className="space-y-8">
      {/* Filter toolbar */}
      <section
        aria-label="Restaurant filters"
        className="glass-surface rounded-3xl p-4 sm:p-5"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center gap-2 text-xs font-semibold tracking-[0.16em] text-[#D6A45B] uppercase">
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            Filters &amp; Sorting
          </div>
          {hasFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="inline-flex min-h-8 items-center gap-1 rounded-full border border-white/12 px-3 text-xs font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              Reset
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">City</span>
            <select
              value={city}
              onChange={(e) => updateParams({ city: e.target.value || null })}
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="">All cities (or saved profile)</option>
              {DATASET_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Cuisine</span>
            <select
              value={cuisine}
              onChange={(e) => updateParams({ cuisine: e.target.value || null })}
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="">All cuisines</option>
              {DATASET_CUISINES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Min rating</span>
            <select
              value={minRating}
              onChange={(e) => updateParams({ min_rating: e.target.value || null })}
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="">Any rating</option>
              <option value="3.5">3.5+</option>
              <option value="4.0">4.0+</option>
              <option value="4.5">4.5+</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Max price band</span>
            <select
              value={maxPriceBand}
              onChange={(e) =>
                updateParams({ max_price_band: e.target.value || null })
              }
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="">Any price band</option>
              <option value="1">₹ (Band 1)</option>
              <option value="2">₹₹ (Up to Band 2)</option>
              <option value="3">₹₹₹ (Up to Band 3)</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Sort by</span>
            <select
              value={sortBy}
              onChange={(e) =>
                updateParams({ sort_by: e.target.value || "rating" })
              }
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="rating">Highest rating</option>
              <option value="price">Price band (low to high)</option>
              <option value="eta">Fastest ETA</option>
            </select>
          </label>

          <div className="flex items-end">
            <button
              type="button"
              aria-pressed={vegOnly}
              onClick={() => updateParams({ veg_only: vegOnly ? null : "true" })}
              className={`min-h-10 w-full rounded-xl border px-3 text-xs font-semibold transition ${
                vegOnly
                  ? "border-[#39B878]/60 bg-[#39B878]/15 text-[#39B878]"
                  : "border-white/12 bg-[#0E0D0D] text-[#B5ADB0] hover:border-white/25 hover:text-white"
              }`}
            >
              Strict Pure Veg: {vegOnly ? "ON" : "OFF"}
            </button>
          </div>
        </div>
      </section>

      {/* Result metadata */}
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-[#B5ADB0]">
        <p aria-live="polite">
          {loading
            ? "Loading restaurants..."
            : error
              ? "Unable to load results"
              : total === 0
                ? "0 restaurants match your filters"
                : `Showing ${shownFrom}–${shownTo} of ${total} restaurants`}
          {data?.applied_city && !loading && (
            <span className="ml-2 text-xs text-[#81787B]">
              · City: {data.applied_city} (
              {data.city_source === "profile" ? "saved profile" : "filter"})
            </span>
          )}
        </p>
      </div>

      {/* States: Loading / Error / Empty / Results */}
      {loading ? (
        <div
          aria-label="Loading restaurants"
          className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3"
        >
          {Array.from({ length: 6 }).map((_, i) => (
            <div
              key={i}
              className="h-64 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]"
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
              Could not load restaurants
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
        <div className="glass-surface flex flex-col items-center gap-3 rounded-3xl px-6 py-12 text-center">
          <UtensilsCrossed className="h-8 w-8 text-[#D6A45B]" aria-hidden="true" />
          <h2 className="font-heading text-xl font-bold text-white">
            No restaurants found
          </h2>
          <p className="max-w-md text-sm leading-relaxed text-[#B5ADB0]">
            {vegOnly
              ? "Strict pure-veg returned 0 results because all restaurants in the current dataset also serve egg or non-veg dishes. Turn off Strict Pure Veg to browse restaurants offering vegetarian dishes."
              : "Try widening your rating, price band, cuisine, or city filter."}
          </p>
          <Button type="button" variant="secondary" size="sm" onClick={resetFilters}>
            Reset filters
          </Button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {data?.items.map((restaurant) => (
              <LiveRestaurantCard
                key={restaurant.id}
                restaurant={restaurant}
                backQuery={currentQuery}
              />
            ))}
          </div>

          {total > PAGE_SIZE && (
            <nav
              aria-label="Restaurant pagination"
              className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] pt-6"
            >
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={offset <= 0}
                onClick={() =>
                  updateParams(
                    { offset: String(Math.max(0, offset - PAGE_SIZE)) },
                    false
                  )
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
                onClick={() =>
                  updateParams({ offset: String(offset + PAGE_SIZE) }, false)
                }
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
