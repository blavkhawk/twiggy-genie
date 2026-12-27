"use client";

import { motion } from "framer-motion";
import { ArrowUpRight } from "lucide-react";
import { WORKSPACE_SUGGESTIONS } from "@/types/workspace";

interface SuggestionChipsProps {
  onSelect: (suggestion: string) => void;
}

export function SuggestionChips({ onSelect }: SuggestionChipsProps) {
  return (
    <div
      aria-label="Suggested prompts"
      className="mt-8 grid w-full max-w-2xl grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3"
    >
      {WORKSPACE_SUGGESTIONS.map((text, idx) => (
        <motion.button
          key={text}
          type="button"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: 0.1 + idx * 0.05, ease: "easeOut" }}
          onClick={() => onSelect(text)}
          className="group glass-surface flex min-h-12 items-center justify-between gap-2 rounded-2xl px-4 py-3 text-left text-xs font-medium text-[#D8D0D2] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#FF6B24]/45 hover:bg-[#390D12]/30 hover:text-white sm:text-[13px]"
        >
          <span>{text}</span>
          <ArrowUpRight
            className="h-3.5 w-3.5 shrink-0 text-[#81787B] transition-colors group-hover:text-[#FF8A3D]"
            aria-hidden="true"
          />
        </motion.button>
      ))}
    </div>
  );
}
