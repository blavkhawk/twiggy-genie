import type { Metadata } from "next";
import { Suspense } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { OrdersHistoryClient } from "@/components/orders/OrdersHistoryClient";

export const metadata: Metadata = {
  title: "Your Orders | Twiggy Genie",
  description: "View, track, and cancel eligible Twiggy Genie orders.",
};

export default function OrdersPage() {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main id="main-content" className="px-5 pt-28 pb-20 sm:px-6 sm:pt-32">
        <Suspense
          fallback={
            <div className="mx-auto max-w-4xl space-y-4">
              <div className="h-36 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
              <div className="h-36 animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
            </div>
          }
        >
          <OrdersHistoryClient />
        </Suspense>
      </main>
    </div>
  );
}
