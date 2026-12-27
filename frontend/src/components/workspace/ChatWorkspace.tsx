"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown, ShoppingCart } from "lucide-react";
import { ChatEmptyState } from "@/components/workspace/ChatEmptyState";
import { ChatHeader } from "@/components/workspace/ChatHeader";
import { ChatMessageList } from "@/components/workspace/ChatMessageList";
import { MessageComposer } from "@/components/workspace/MessageComposer";
import { useCart } from "@/components/providers/CartProvider";
import type { WorkspaceMessage } from "@/types/workspace";

const NEAR_BOTTOM_THRESHOLD_PX = 120;

interface ChatWorkspaceProps {
  draft: string;
  onDraftChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  onRetry: (prompt: string) => void;
  isStreaming: boolean;
  onOpenCartDrawer?: () => void;
  messages: readonly WorkspaceMessage[];
}

export function ChatWorkspace({
  draft,
  onDraftChange,
  onSend,
  onStop,
  onRetry,
  isStreaming,
  onOpenCartDrawer,
  messages,
}: ChatWorkspaceProps) {
  const { itemCount } = useCart();
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const shouldStickRef = useRef(true);
  const prevMessageCountRef = useRef(messages.length);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);

  const handleScroll = useCallback(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distanceFromBottom <= NEAR_BOTTOM_THRESHOLD_PX;
    shouldStickRef.current = nearBottom;
    setShowJumpToLatest(!nearBottom && messages.length > 0);
  }, [messages.length]);

  const jumpToLatest = useCallback(() => {
    const el = scrollContainerRef.current;
    if (!el) return;
    shouldStickRef.current = true;
    setShowJumpToLatest(false);
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, []);

  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el || messages.length === 0) {
      prevMessageCountRef.current = messages.length;
      return;
    }

    const addedNewMessage = messages.length > prevMessageCountRef.current;
    prevMessageCountRef.current = messages.length;

    if (shouldStickRef.current || addedNewMessage) {
      if (addedNewMessage && !isStreaming) {
        el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
      } else {
        // Instant scroll during active streaming deltas avoids smooth-scroll queuing jank.
        el.scrollTop = el.scrollHeight;
      }
      shouldStickRef.current = true;
    }
  }, [messages, isStreaming]);

  return (
    <main
      id="main-content"
      className="relative flex min-h-0 min-w-0 flex-1 flex-col bg-[#080808]"
    >
      {/* Restrained ambient burgundy/orange top glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-72 bg-[radial-gradient(ellipse_60%_65%_at_50%_0%,rgba(101,15,24,0.3),rgba(255,107,36,0.06)_55%,transparent_80%)]"
      />

      <div className="relative z-10 flex items-center justify-between gap-2">
        <div className="min-w-0 flex-1">
          <ChatHeader />
        </div>
        {onOpenCartDrawer && (
          <button
            type="button"
            onClick={onOpenCartDrawer}
            className="mr-4 hidden min-h-9 shrink-0 items-center gap-1.5 rounded-full border border-white/12 bg-white/[0.04] px-3.5 text-xs font-medium text-[#FF8A3D] transition hover:border-[#FF6B24]/50 lg:inline-flex xl:hidden"
          >
            <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
            Cart ({itemCount})
          </button>
        )}
      </div>

      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="workspace-scroll relative z-10 flex min-h-0 flex-1 flex-col overflow-x-hidden overflow-y-auto"
      >
        {messages.length === 0 ? (
          <div className="flex flex-1 items-center justify-center">
            <ChatEmptyState
              onSelectSuggestion={(text) => {
                onDraftChange(text);
                const el = document.getElementById("workspace-message-input");
                if (el instanceof HTMLTextAreaElement) el.focus();
              }}
            />
          </div>
        ) : (
          <ChatMessageList
            messages={messages}
            onRetry={onRetry}
            onOpenCartPanel={onOpenCartDrawer}
          />
        )}
      </div>

      {showJumpToLatest && messages.length > 0 && (
        <div className="pointer-events-none relative z-20 flex h-0 justify-center">
          <button
            type="button"
            onClick={jumpToLatest}
            aria-label="Jump to latest messages"
            className="pointer-events-auto inline-flex min-h-8 -translate-y-11 items-center gap-1.5 rounded-full border border-[#FF6B24]/45 bg-[#191314]/95 px-3.5 text-[11px] font-semibold text-[#FF8A3D] shadow-lg backdrop-blur-md transition hover:border-[#FF6B24] hover:text-white"
          >
            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
            {isStreaming ? "Jump to live reply" : "Jump to latest"}
          </button>
        </div>
      )}

      <div className="relative z-10 shrink-0">
        <MessageComposer
          value={draft}
          onChange={onDraftChange}
          onSend={onSend}
          onStop={onStop}
          isStreaming={isStreaming}
        />
      </div>
    </main>
  );
}
