"use client";

import { Menu, ShoppingCart, Sparkles } from "lucide-react";

interface WorkspaceHeaderProps {
  onOpenNav: () => void;
  onOpenCart: () => void;
  cartItemCount?: number;
}

export function WorkspaceHeader({
  onOpenNav,
  onOpenCart,
  cartItemCount = 0,
}: WorkspaceHeaderProps) {
  return (
    <header className="flex items-center justify-between gap-3 border-b border-white/[0.07] bg-[#0B0A0A]/95 px-4 py-2.5 backdrop-blur-md lg:hidden">
      <button
        type="button"
        onClick={onOpenNav}
        aria-label="Open navigation menu"
        className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/[0.03] text-white transition hover:border-[#FF6B24]/45"
      >
        <Menu className="h-5 w-5" aria-hidden="true" />
      </button>

      <div className="inline-flex items-center gap-2">
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18]">
          <Sparkles className="h-3.5 w-3.5 text-white" aria-hidden="true" />
        </span>
        <span className="font-heading text-base font-bold text-white">
          Twiggy <span className="text-[#FF8A3D]">Genie</span>
        </span>
      </div>

      <button
        type="button"
        onClick={onOpenCart}
        aria-label={`Open cart panel (${cartItemCount} items)`}
        className="relative inline-flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/[0.03] text-[#FF8A3D] transition hover:border-[#FF6B24]/45"
      >
        <ShoppingCart className="h-4 w-4" aria-hidden="true" />
        <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#FF6B24] px-1 text-[10px] font-bold text-[#080808]">
          {cartItemCount}
        </span>
      </button>
    </header>
  );
}
