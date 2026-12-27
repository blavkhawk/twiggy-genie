import type { Metadata } from "next";
import { Suspense } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { RestaurantDetailClient } from "@/components/discovery/RestaurantDetailClient";

export const metadata: Metadata = {
  title: "Restaurant Menu | Twiggy Genie",
  description:
    "Browse restaurant details and dietary-aware menu listings backed by live Twiggy Genie data.",
};

interface RestaurantDetailPageProps {
  params: Promise<{ restaurantId: string }>;
}

async function DetailContent({ params }: RestaurantDetailPageProps) {
  const { restaurantId } = await params;
  return <RestaurantDetailClient restaurantId={restaurantId} />;
}

export default function RestaurantDetailPage({
  params,
}: RestaurantDetailPageProps) {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main
        id="main-content"
        className="mx-auto max-w-6xl px-5 pt-28 pb-20 sm:px-6 sm:pt-32"
      >
        <Suspense
          fallback={
            <div className="space-y-6">
              <div className="h-44 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-36 animate-pulse rounded-2xl border border-white/[0.06] bg-[#111010]"
                  />
                ))}
              </div>
            </div>
          }
        >
          <DetailContent params={params} />
        </Suspense>
      </main>
      <Footer />
    </div>
  );
}
