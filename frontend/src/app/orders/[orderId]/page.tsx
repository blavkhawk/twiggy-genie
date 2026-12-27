import type { Metadata } from "next";
import { Suspense } from "react";
import { Navbar } from "@/components/layout/Navbar";
import { OrderTrackClient } from "@/components/orders/OrderTrackClient";

export const metadata: Metadata = {
  title: "Track Order | Twiggy Genie",
  description: "Track your confirmed Twiggy Genie order status.",
};

interface OrderPageProps {
  params: Promise<{ orderId: string }>;
}

async function OrderContent({ params }: OrderPageProps) {
  const { orderId } = await params;
  return <OrderTrackClient orderId={orderId} />;
}

export default function OrderPage({ params }: OrderPageProps) {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main id="main-content" className="px-5 pt-28 pb-20 sm:px-6 sm:pt-32">
        <Suspense
          fallback={
            <div className="mx-auto h-64 max-w-3xl animate-pulse rounded-3xl border border-white/[0.06] bg-[#111010]" />
          }
        >
          <OrderContent params={params} />
        </Suspense>
      </main>
    </div>
  );
}
