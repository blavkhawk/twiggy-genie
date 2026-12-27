import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft, Bookmark, Compass, Info, Sparkles } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/Button";

export const metadata: Metadata = {
  title: "Saved Restaurants | Twiggy Genie",
  description: "Saved restaurants status in Twiggy Genie.",
};

export default function SavedRestaurantsPage() {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main id="main-content" className="px-5 pt-28 pb-20 sm:px-6 sm:pt-32">
        <div className="mx-auto max-w-3xl space-y-6">
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href="/chat"
              className="inline-flex min-h-10 items-center gap-2 rounded-full border border-white/12 bg-white/[0.03] px-4 text-sm font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Workspace
            </Link>
          </div>

          <header className="space-y-2">
            <p className="text-xs font-semibold tracking-[0.18em] text-[#D6A45B] uppercase">
              Favorites
            </p>
            <h1 className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Saved Restaurants
            </h1>
          </header>

          <section className="glass-surface flex flex-col items-center gap-5 rounded-3xl px-6 py-14 text-center sm:px-10">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl border border-[#D6A45B]/30 bg-[#390D12]/45 text-[#D6A45B]">
              <Bookmark className="h-6 w-6" aria-hidden="true" />
            </span>

            <div className="max-w-lg space-y-2">
              <h2 className="font-heading text-2xl font-bold text-white">
                Persistent saved restaurants are not yet supported
              </h2>
              <p className="text-sm leading-relaxed text-[#B5ADB0]">
                The current backend database schema and API do not include a
                saved-restaurants or bookmarks endpoint. Rather than storing
                favorites only in browser storage, this page stays honest until
                server-side persistence is added.
              </p>
            </div>

            <div className="flex max-w-lg items-start gap-2.5 rounded-2xl border border-[#D6A45B]/30 bg-[#D6A45B]/[0.08] p-4 text-left text-xs leading-relaxed text-[#EED5AC]">
              <Info
                className="mt-0.5 h-4 w-4 shrink-0 text-[#D6A45B]"
                aria-hidden="true"
              />
              <p>
                <strong className="font-semibold">Backend capability note:</strong>{" "}
                No <code>saved_restaurants</code> table or{" "}
                <code>/api/users/me/saved</code> routes exist in the backend
                yet. You can still browse all 120 live restaurants and ask Genie
                to remember preferences within an active chat session.
              </p>
            </div>

            <div className="flex flex-wrap justify-center gap-3 pt-2">
              <Button href="/restaurants" variant="primary" size="sm">
                <Compass className="h-3.5 w-3.5" aria-hidden="true" />
                Explore Restaurants
              </Button>
              <Button href="/chat" variant="secondary" size="sm">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Chat with Genie
              </Button>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
