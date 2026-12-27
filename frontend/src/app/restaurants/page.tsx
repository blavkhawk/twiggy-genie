import type { Metadata } from "next";
import { Suspense } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { RestaurantDiscoveryClient } from "@/components/discovery/RestaurantDiscoveryClient";

export const metadata: Metadata = {
  title: "Explore Restaurants | Twiggy Genie",
  description:
    "Discover restaurants across Bengaluru, Mumbai, Delhi, Hyderabad, Pune, and Chennai with real filters and estimated ETAs.",
};

export default function RestaurantsPage() {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main
        id="main-content"
        className="relative mx-auto max-w-6xl px-5 pt-28 pb-20 sm:px-6 sm:pt-32"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-80 bg-[radial-gradient(ellipse_60%_65%_at_50%_0%,rgba(101,15,24,0.34),rgba(255,107,36,0.08)_55%,transparent_80%)]"
        />

        <div className="mb-8 space-y-2">
          <p className="text-xs font-semibold tracking-[0.2em] text-[#FF8A3D] uppercase">
            Live Restaurant Discovery
          </p>
          <h1 className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-[2.75rem]">
            Explore Restaurants
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-[#B5ADB0] sm:text-base">
            Filter real kitchens by city, cuisine, strict pure-veg status,
            rating, price band, and estimated delivery time.
          </p>
        </div>

        <Suspense
          fallback={
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <div
                  key={i}
                  className="h-64 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]"
                />
              ))}
            </div>
          }
        >
          <RestaurantDiscoveryClient />
        </Suspense>
      </main>
      <Footer />
    </div>
  );
}
