import { SectionHeading } from "@/components/ui/SectionHeading";
import { CuisineCard } from "@/components/ui/CuisineCard";
import { POPULAR_CUISINES } from "@/lib/sample-data";

export function PopularCuisines() {
  return (
    <section
      id="cuisines"
      aria-labelledby="cuisines-heading"
      className="relative border-y border-white/[0.06] bg-[#0D0B0C] py-20 sm:py-24"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-0 bg-[radial-gradient(ellipse_60%_50%_at_50%_50%,rgba(57,13,18,0.28),transparent_70%)]"
      />
      <div className="relative z-10 mx-auto max-w-6xl px-5 sm:px-6">
        <SectionHeading
          id="cuisines-heading"
          eyebrow="Popular Cuisines"
          title="What are you in the mood for?"
          description="Explore distinct kitchens crafted for bold flavours and everyday comfort."
        />

        <div className="no-scrollbar -mx-5 mt-10 flex snap-x snap-mandatory gap-4 overflow-x-auto px-5 pb-2 sm:mx-0 sm:grid sm:grid-cols-2 sm:overflow-visible sm:px-0 sm:pb-0 lg:grid-cols-3">
          {POPULAR_CUISINES.map((cuisine, idx) => (
            <CuisineCard key={cuisine.id} cuisine={cuisine} index={idx} />
          ))}
        </div>
      </div>
    </section>
  );
}
