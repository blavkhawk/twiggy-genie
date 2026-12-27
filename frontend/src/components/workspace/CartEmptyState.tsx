import { UtensilsCrossed } from "lucide-react";

export function CartEmptyState() {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-white/10 bg-white/[0.02] px-5 py-9 text-center">
      <div className="mb-3.5 flex h-12 w-12 items-center justify-center rounded-2xl border border-[#FF6B24]/20 bg-[#390D12]/40">
        <UtensilsCrossed
          className="h-5 w-5 text-[#FF8A3D]"
          aria-hidden="true"
        />
      </div>
      <h3 className="font-heading text-base font-semibold text-white">
        Your cart is waiting.
      </h3>
      <p className="mt-1.5 max-w-[220px] text-xs leading-relaxed text-[#81787B]">
        Ask Genie to find something delicious and add it here.
      </p>
    </div>
  );
}
