"use client";

import { motion } from "framer-motion";

interface UserMessageProps {
  content: string;
  timestamp: string;
}

export function UserMessage({ content, timestamp }: UserMessageProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      className="flex flex-col items-end gap-1"
    >
      <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-[#FF6B24]/30 bg-gradient-to-br from-[#390D12]/90 to-[#240B0E]/90 px-4 py-3 text-sm leading-relaxed text-white shadow-md sm:max-w-[75%]">
        <p className="whitespace-pre-wrap break-words">{content}</p>
      </div>
      <time className="px-1 text-[11px] text-[#81787B]">{timestamp}</time>
    </motion.div>
  );
}
