"use client";

import { Send, Square } from "lucide-react";

interface MessageComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop?: () => void;
  isStreaming?: boolean;
}

export function MessageComposer({
  value,
  onChange,
  onSend,
  onStop,
  isStreaming = false,
}: MessageComposerProps) {
  const canSubmit = !isStreaming && value.trim().length > 0;

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (canSubmit) onSend();
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isStreaming) {
      onStop?.();
      return;
    }
    if (canSubmit) onSend();
  };

  return (
    <div className="border-t border-white/[0.07] bg-[#0B0A0A]/90 px-3 pt-3 pb-[max(0.875rem,env(safe-area-inset-bottom))] backdrop-blur-md sm:px-6 sm:pb-[max(1rem,env(safe-area-inset-bottom))]">
      <form
        onSubmit={handleSubmit}
        className="mx-auto w-full max-w-3xl space-y-2"
      >
        <div className="glass-surface flex items-end gap-2 rounded-2xl p-2 transition-colors focus-within:border-[#FF6B24]/55">
          <label htmlFor="workspace-message-input" className="sr-only">
            Message Genie
          </label>
          <textarea
            id="workspace-message-input"
            rows={1}
            value={value}
            disabled={isStreaming}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe what you're craving, your budget, or dietary needs..."
            className="max-h-36 min-h-11 w-full min-w-0 resize-y bg-transparent px-3 py-2.5 text-sm leading-relaxed text-white placeholder:text-[#81787B] focus:outline-none disabled:opacity-60"
          />
          {isStreaming ? (
            <button
              type="submit"
              aria-label="Stop generating response"
              title="Stop response"
              className="inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-[#FF6B24]/60 bg-[#390D12] px-3 text-xs font-semibold text-[#FF8A3D] transition hover:bg-[#650F18] hover:text-white"
            >
              <Square className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
              <span className="hidden sm:inline">Stop</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSubmit}
              aria-label="Send message to Genie"
              className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B24] to-[#FF8A3D] text-[#080808] shadow-md transition hover:brightness-110 active:scale-95 disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:brightness-100"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-[#81787B]">
          <span>
            <kbd className="rounded border border-white/10 bg-white/[0.04] px-1.5 py-0.5 text-[10px] text-[#B5ADB0]">
              Enter
            </kbd>{" "}
            to send ·{" "}
            <kbd className="rounded border border-white/10 bg-white/[0.04] px-1.5 py-0.5 text-[10px] text-[#B5ADB0]">
              Shift + Enter
            </kbd>{" "}
            new line
          </span>
          <span>Live Genie streaming · Sessions are in-memory</span>
        </div>
      </form>
    </div>
  );
}
