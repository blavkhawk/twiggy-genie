import { SectionHeading } from "@/components/ui/SectionHeading";
import { RestaurantCard } from "@/components/ui/RestaurantCard";
import { SAMPLE_RESTAURANTS } from "@/lib/sample-data";

export function TrendingRestaurants() {
  return (
    <section
      id="trending"
      aria-labelledby="trending-heading"
      className="relative py-20 sm:py-24 lg:py-28"
    >
      <div className="mx-auto max-w-6xl px-5 sm:px-6">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <SectionHeading
            id="trending-heading"
            eyebrow="Curated Preview"
            title="Trending around your cravings"
            description="Discover places worth coming back to."
            badge={
              <span className="rounded-full border border-[#D6A45B]/35 bg-[#D6A45B]/10 px-3 py-0.5 text-[11px] font-semibold tracking-wider text-[#D6A45B] uppercase">
                Sample Preview Data
              </span>
            }
          />
          <p className="max-w-xs text-xs leading-relaxed text-[#81787B] sm:text-right">
            Static sample cards for design preview only. Live restaurant
            discovery connects in a later frontend stage.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {SAMPLE_RESTAURANTS.map((restaurant, idx) => (
            <RestaurantCard
              key={restaurant.id}
              restaurant={restaurant}
              index={idx}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
