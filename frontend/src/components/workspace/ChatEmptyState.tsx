"use client";

import { motion } from "framer-motion";
import { Sparkles } from "lucide-react";
import { SuggestionChips } from "@/components/workspace/SuggestionChips";

interface ChatEmptyStateProps {
  onSelectSuggestion: (text: string) => void;
}

export function ChatEmptyState({ onSelectSuggestion }: ChatEmptyStateProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, ease: "easeOut" }}
      className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 py-10 text-center sm:px-6 sm:py-14"
    >
      <div className="relative mb-6 flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_40px_rgba(255,107,36,0.35)]">
        <Sparkles className="h-7 w-7 text-white" aria-hidden="true" />
      </div>

      <p className="text-[11px] font-semibold tracking-[0.2em] text-[#D6A45B] uppercase">
        Twiggy Genie Workspace
      </p>
      <h2 className="font-heading mt-3 text-3xl font-bold tracking-tight text-white sm:text-4xl">
        What are you craving today?
      </h2>
      <p className="mt-3 max-w-lg text-sm leading-relaxed text-[#B5ADB0] sm:text-base">
        I&apos;m Genie, your personal food companion. Tell me what you&apos;re in
        the mood for, and let&apos;s find something delicious.
      </p>

      <SuggestionChips onSelect={onSelectSuggestion} />

      <p className="mt-6 max-w-md text-[11px] leading-relaxed text-[#81787B]">
        Genie uses live MCP tools for restaurant discovery, menus, and cart
        updates. Orders always require your explicit confirmation.
      </p>
    </motion.div>
  );
}
