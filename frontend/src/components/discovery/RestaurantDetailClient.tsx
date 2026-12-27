"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Clock,
  Leaf,
  MapPin,
  Search,
  ShieldAlert,
  ShoppingCart,
  Star,
} from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { DishCard } from "@/components/discovery/DishCard";
import { SmartOrderPanel } from "@/components/workspace/SmartOrderPanel";
import { useCart } from "@/components/providers/CartProvider";
import { Button } from "@/components/ui/Button";
import type {
  DishVegType,
  MenuResponse,
  MenuSortOption,
  RestaurantDetail,
} from "@/types/commerce";

interface RestaurantDetailClientProps {
  restaurantId: string;
}

const MENU_PAGE_SIZE = 12;

export function RestaurantDetailClient({
  restaurantId,
}: RestaurantDetailClientProps) {
  const { itemCount } = useCart();
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false);
  const cartDrawerRef = useRef<HTMLDivElement | null>(null);
  const cartTriggerRef = useRef<HTMLButtonElement | null>(null);
  const searchParams = useSearchParams();

  useEffect(() => {
    if (!cartDrawerOpen) return;
    const focusTarget = cartDrawerRef.current?.querySelector<HTMLElement>(
      'button[aria-label^="Close"], button, a[href]'
    );
    focusTarget?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setCartDrawerOpen(false);
        cartTriggerRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [cartDrawerOpen]);

  const closeCartDrawer = () => {
    setCartDrawerOpen(false);
    cartTriggerRef.current?.focus();
  };
  const backQuery = searchParams.toString();
  const backHref = backQuery ? `/restaurants?${backQuery}` : "/restaurants";

  const [search, setSearch] = useState("");
  const [vegType, setVegType] = useState<DishVegType | "">("");
  const [jainOnly, setJainOnly] = useState(false);
  const [maxPrice, setMaxPrice] = useState("");
  const [sortBy, setSortBy] = useState<MenuSortOption>("rating");
  const [offset, setOffset] = useState(0);
  const [reloadNonce, setReloadNonce] = useState(0);

  const restRequestKey = `${restaurantId}#${reloadNonce}`;
  const [restState, setRestState] = useState<{
    key: string;
    data: RestaurantDetail | null;
    error: string | null;
  }>({ key: "", data: null, error: null });

  const restLoading = restState.key !== restRequestKey;
  const restaurant = restLoading ? null : restState.data;
  const restError = restLoading ? null : restState.error;

  const menuParams = new URLSearchParams();
  if (search.trim()) menuParams.set("search", search.trim());
  if (vegType) menuParams.set("veg_type", vegType);
  if (jainOnly) menuParams.set("jain_only", "true");
  if (maxPrice.trim()) menuParams.set("max_price", maxPrice.trim());
  menuParams.set("sort_by", sortBy);
  menuParams.set("limit", String(MENU_PAGE_SIZE));
  menuParams.set("offset", String(offset));
  const menuQueryString = menuParams.toString();
  const menuRequestKey = `${restaurantId}?${menuQueryString}#${reloadNonce}`;

  const [menuState, setMenuState] = useState<{
    key: string;
    data: MenuResponse | null;
    error: string | null;
  }>({ key: "", data: null, error: null });

  const menuLoading = menuState.key !== menuRequestKey;
  const menu = menuLoading ? null : menuState.data;
  const menuError = menuLoading ? null : menuState.error;

  useEffect(() => {
    const controller = new AbortController();

    fetch(`/api/restaurants/${encodeURIComponent(restaurantId)}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(
            (body && typeof body.error === "string" && body.error) ||
              (res.status === 404
                ? "Restaurant not found."
                : "Could not load restaurant details.")
          );
        }
        return body as RestaurantDetail;
      })
      .then((json) => {
        if (!controller.signal.aborted) {
          setRestState({ key: restRequestKey, data: json, error: null });
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setRestState({
          key: restRequestKey,
          data: null,
          error:
            err instanceof Error
              ? err.message
              : "Could not load restaurant details.",
        });
      });

    return () => controller.abort();
  }, [restaurantId, restRequestKey]);

  useEffect(() => {
    const controller = new AbortController();

    fetch(
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu?${menuQueryString}`,
      { cache: "no-store", signal: controller.signal }
    )
      .then(async (res) => {
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw new Error(
            (body && typeof body.error === "string" && body.error) ||
              "Could not load restaurant menu."
          );
        }
        return body as MenuResponse;
      })
      .then((json) => {
        if (!controller.signal.aborted) {
          setMenuState({ key: menuRequestKey, data: json, error: null });
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setMenuState({
          key: menuRequestKey,
          data: null,
          error:
            err instanceof Error ? err.message : "Could not load restaurant menu.",
        });
      });

    return () => controller.abort();
  }, [restaurantId, menuQueryString, menuRequestKey]);

  if (restLoading) {
    return (
      <div className="space-y-6">
        <div className="h-44 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="h-40 animate-pulse rounded-2xl border border-white/[0.06] bg-[#111010]"
            />
          ))}
        </div>
      </div>
    );
  }

  if (restError || !restaurant) {
    return (
      <div
        role="alert"
        className="glass-surface flex flex-col items-center gap-4 rounded-3xl px-6 py-12 text-center"
      >
        <AlertCircle className="h-8 w-8 text-red-400" aria-hidden="true" />
        <h1 className="font-heading text-2xl font-bold text-white">
          {restError || "Restaurant not found"}
        </h1>
        <div className="flex flex-wrap justify-center gap-3">
          <Button href={backHref} variant="secondary" size="sm">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Restaurants
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => setReloadNonce((n) => n + 1)}
          >
            Retry
          </Button>
        </div>
      </div>
    );
  }

  const totalDishes = menu?.total ?? 0;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href={backHref}
          className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/12 bg-white/[0.03] px-3.5 text-xs font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Explore Restaurants
        </Link>

        <button
          ref={cartTriggerRef}
          type="button"
          onClick={() => setCartDrawerOpen(true)}
          aria-label={`Open cart drawer (${itemCount} items)`}
          className="inline-flex min-h-9 items-center gap-2 rounded-full border border-[#FF6B24]/40 bg-[#FF6B24]/12 px-4 text-xs font-semibold text-[#FF8A3D] transition hover:border-[#FF6B24]/70 hover:bg-[#FF6B24]/20"
        >
          <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
          Cart ({itemCount})
        </button>
      </div>

      {/* Restaurant summary card */}
      <section className="overflow-hidden rounded-3xl border border-white/[0.08] bg-gradient-to-br from-[#390D12]/50 via-[#131011] to-[#111010] p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-[#FF8A3D]">
                {restaurant.cuisine}
              </span>
              <span className="text-[#81787B]">·</span>
              <span className="inline-flex items-center gap-1 text-[#B5ADB0]">
                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                {restaurant.city}
              </span>
              <span className="rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-[#81787B]">
                {restaurant.id}
              </span>
            </div>

            <h1 className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl">
              {restaurant.name}
            </h1>
          </div>

          <span
            className={`rounded-full border px-3.5 py-1 text-xs font-semibold tracking-wider uppercase ${
              restaurant.is_open
                ? "border-[#39B878]/40 bg-[#39B878]/12 text-[#39B878]"
                : "border-red-400/45 bg-red-500/15 text-red-200"
            }`}
          >
            {restaurant.is_open ? "Open Now" : "Currently Closed"}
          </span>
        </div>

        {!restaurant.is_open && (
          <div
            role="status"
            className="mt-5 flex items-start gap-2.5 rounded-2xl border border-red-400/35 bg-red-500/10 p-3.5 text-sm text-red-200"
          >
            <AlertCircle
              className="mt-0.5 h-4 w-4 shrink-0 text-red-300"
              aria-hidden="true"
            />
            <p>
              This restaurant is currently closed and cannot accept orders. You
              can still browse its menu below.
            </p>
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-3 text-xs text-[#E6E0E2]">
          {restaurant.rating !== null && (
            <span className="inline-flex items-center gap-1 rounded-full border border-white/12 bg-[#080808]/60 px-3 py-1 font-semibold">
              <Star
                className="h-3.5 w-3.5 fill-[#D6A45B] text-[#D6A45B]"
                aria-hidden="true"
              />
              {restaurant.rating.toFixed(1)}
            </span>
          )}
          <span className="rounded-full border border-[#D6A45B]/35 bg-[#D6A45B]/10 px-3 py-1 font-semibold text-[#D6A45B]">
            {"₹".repeat(Math.min(3, Math.max(1, restaurant.price_band)))} (Price
            band {restaurant.price_band})
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-white/12 bg-[#080808]/60 px-3 py-1">
            <Clock className="h-3.5 w-3.5 text-[#39B878]" aria-hidden="true" />~
            {restaurant.eta.estimated_eta_mins} min est. ETA
          </span>
          {restaurant.open_hours && (
            <span className="rounded-full border border-white/10 bg-[#080808]/50 px-3 py-1 text-[#B5ADB0]">
              Hours: {restaurant.open_hours}
            </span>
          )}
          <span className="rounded-full border border-white/10 bg-[#080808]/50 px-3 py-1 text-[#B5ADB0]">
            {restaurant.dish_count} dishes · {restaurant.veg_dish_count} veg ·{" "}
            {restaurant.jain_dish_count} Jain-friendly
          </span>
        </div>

        {/* Untrusted dataset description rendered strictly as plain text */}
        {restaurant.description && (
          <div className="mt-5 rounded-2xl border border-white/[0.08] bg-[#0B0A0A]/80 p-4">
            <p className="mb-1 inline-flex items-center gap-1.5 text-[10px] font-semibold tracking-wider text-[#81787B] uppercase">
              <ShieldAlert className="h-3 w-3 text-[#D6A45B]" aria-hidden="true" />
              Restaurant Description (untrusted data)
            </p>
            <p className="text-sm leading-relaxed text-[#B5ADB0]">
              {restaurant.description}
            </p>
          </div>
        )}

        <p className="mt-4 text-[11px] text-[#81787B]">
          {restaurant.eta.note}
        </p>
      </section>

      {/* Dietary personalization banner */}
      {menu && (
        <div
          className={`flex items-start gap-2.5 rounded-2xl border px-4 py-3 text-xs ${
            menu.personalized_filtering_applied
              ? "border-[#39B878]/35 bg-[#39B878]/10 text-[#C6F4DB]"
              : "border-[#D6A45B]/35 bg-[#D6A45B]/10 text-[#F0D8B1]"
          }`}
        >
          <Leaf className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-semibold">
              {menu.personalized_filtering_applied
                ? `Personalized filtering active (${menu.applied_diet ?? "profile"}${
                    menu.applied_allergens.length > 0
                      ? ` · avoiding ${menu.applied_allergens.join(", ")}`
                      : ""
                  })`
                : "General menu browsing (sign in for saved diet & allergen filtering)"}
            </p>
            <p className="opacity-85">{menu.filtering_note}</p>
          </div>
        </div>
      )}

      {/* Menu filter toolbar */}
      <section
        aria-label="Menu filters"
        className="glass-surface rounded-3xl p-4 sm:p-5"
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <label className="space-y-1 text-xs lg:col-span-2">
            <span className="text-[#81787B]">Search dish name</span>
            <div className="relative flex items-center">
              <Search
                className="pointer-events-none absolute left-3 h-4 w-4 text-[#81787B]"
                aria-hidden="true"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setOffset(0);
                }}
                placeholder="e.g. dosa, biryani, paneer"
                className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] pr-3 pl-9 text-sm text-white placeholder:text-[#81787B] focus:border-[#FF6B24] focus:outline-none"
              />
            </div>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Dish type</span>
            <select
              value={vegType}
              onChange={(e) => {
                setVegType(e.target.value as DishVegType | "");
                setOffset(0);
              }}
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="">All eligible</option>
              <option value="veg">Veg</option>
              <option value="egg">Egg</option>
              <option value="nonveg">Non-veg</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Max price (₹)</span>
            <input
              type="number"
              min={0}
              step="10"
              value={maxPrice}
              onChange={(e) => {
                setMaxPrice(e.target.value);
                setOffset(0);
              }}
              placeholder="No limit"
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white placeholder:text-[#81787B] focus:border-[#FF6B24] focus:outline-none"
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="text-[#81787B]">Sort dishes</span>
            <select
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value as MenuSortOption);
                setOffset(0);
              }}
              className="min-h-10 w-full rounded-xl border border-white/12 bg-[#0E0D0D] px-3 text-sm text-white focus:border-[#FF6B24] focus:outline-none"
            >
              <option value="rating">Highest rating</option>
              <option value="price">Price: low to high</option>
              <option value="price_desc">Price: high to low</option>
              <option value="prep_time">Fastest prep</option>
            </select>
          </label>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            aria-pressed={jainOnly}
            onClick={() => {
              setJainOnly((prev) => !prev);
              setOffset(0);
            }}
            className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3.5 text-xs font-semibold transition ${
              jainOnly
                ? "border-[#39B878]/60 bg-[#39B878]/15 text-[#39B878]"
                : "border-white/12 bg-[#0E0D0D] text-[#B5ADB0] hover:border-white/25 hover:text-white"
            }`}
          >
            <Leaf className="h-3.5 w-3.5" aria-hidden="true" />
            Jain-friendly only: {jainOnly ? "ON" : "OFF"}
          </button>

          <p className="text-[11px] text-[#81787B]">
            Note: The supplied dataset does not include dish-level categories.
          </p>
        </div>
      </section>

      {/* Menu results */}
      <section aria-label="Menu dishes" className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-heading text-2xl font-bold text-white">Menu</h2>
          <p className="text-xs text-[#B5ADB0]" aria-live="polite">
            {menuLoading
              ? "Loading dishes..."
              : `${totalDishes} eligible ${totalDishes === 1 ? "dish" : "dishes"}`}
          </p>
        </div>

        {menuLoading ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <div
                key={i}
                className="h-36 animate-pulse rounded-2xl border border-white/[0.06] bg-[#111010]"
              />
            ))}
          </div>
        ) : menuError ? (
          <div
            role="alert"
            className="glass-surface flex flex-col items-center gap-3 rounded-3xl px-6 py-10 text-center"
          >
            <AlertCircle className="h-7 w-7 text-red-400" aria-hidden="true" />
            <p className="text-sm text-[#B5ADB0]">{menuError}</p>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => setReloadNonce((n) => n + 1)}
            >
              Retry
            </Button>
          </div>
        ) : menu && menu.items.length === 0 ? (
          <div className="glass-surface rounded-3xl px-6 py-10 text-center">
            <h3 className="font-heading text-lg font-bold text-white">
              No matching dishes
            </h3>
            <p className="mt-1 text-sm text-[#B5ADB0]">
              Try adjusting your search, dish type, Jain filter, or max price.
            </p>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {menu?.items.map((dish) => (
                <DishCard
                  key={dish.id}
                  dish={dish}
                  restaurantIsOpen={restaurant.is_open}
                />
              ))}
            </div>

            {totalDishes > MENU_PAGE_SIZE && (
              <nav
                aria-label="Menu pagination"
                className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] pt-5"
              >
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={offset <= 0}
                  onClick={() =>
                    setOffset((prev) => Math.max(0, prev - MENU_PAGE_SIZE))
                  }
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                  Previous
                </Button>
                <span className="text-xs text-[#B5ADB0]">
                  Page {Math.floor(offset / MENU_PAGE_SIZE) + 1} of{" "}
                  {Math.ceil(totalDishes / MENU_PAGE_SIZE)}
                </span>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={offset + MENU_PAGE_SIZE >= totalDishes}
                  onClick={() => setOffset((prev) => prev + MENU_PAGE_SIZE)}
                >
                  Next
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </nav>
            )}
          </>
        )}
      </section>

      <AnimatePresence>
        {cartDrawerOpen && (
          <div className="fixed inset-0 z-50">
            <motion.button
              type="button"
              aria-label="Dismiss cart drawer"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={closeCartDrawer}
              className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            />
            <motion.div
              ref={cartDrawerRef}
              role="dialog"
              aria-modal="true"
              aria-label="Smart Order Panel"
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              className="absolute inset-y-0 right-0 h-full w-[360px] max-w-[92vw] shadow-2xl"
            >
              <SmartOrderPanel
                showCloseButton
                onClose={closeCartDrawer}
              />
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
