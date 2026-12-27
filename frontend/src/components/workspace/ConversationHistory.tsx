"use client";

import { MessageSquare } from "lucide-react";
import type { ConversationListItem } from "@/types/workspace";

interface ConversationHistoryProps {
  conversations: readonly ConversationListItem[];
  activeConversationId: string | null;
  onSelect?: (id: string) => void;
}

export function ConversationHistory({
  conversations,
  activeConversationId,
  onSelect,
}: ConversationHistoryProps) {
  return (
    <div className="flex flex-col gap-2">
      <h2 className="px-3 text-[11px] font-semibold tracking-[0.16em] text-[#81787B] uppercase">
        Recent Conversations
      </h2>

      {conversations.length === 0 ? (
        <div className="mx-1 rounded-2xl border border-dashed border-white/10 bg-white/[0.02] px-3.5 py-4 text-center">
          <MessageSquare
            className="mx-auto h-4 w-4 text-[#81787B]"
            aria-hidden="true"
          />
          <p className="mt-2 text-xs font-medium text-[#B5ADB0]">
            No conversations yet
          </p>
          <p className="mt-1 text-[11px] leading-relaxed text-[#81787B]">
            Your active session chats appear here while the backend server runs (in-memory).
          </p>
        </div>
      ) : (
        <ul className="space-y-1">
          {conversations.map((conv) => {
            const active = conv.id === activeConversationId;
            return (
              <li key={conv.id}>
                <button
                  type="button"
                  onClick={() => onSelect?.(conv.id)}
                  aria-current={active ? "true" : undefined}
                  className={`flex min-h-10 w-full flex-col items-start rounded-xl px-3 py-2 text-left transition ${
                    active
                      ? "border border-[#FF6B24]/35 bg-[#FF6B24]/12 text-white"
                      : "border border-transparent text-[#B5ADB0] hover:bg-white/[0.04] hover:text-white"
                  }`}
                >
                  <span className="line-clamp-1 text-xs font-medium">
                    {conv.title}
                  </span>
                  <span className="text-[11px] text-[#81787B]">
                    {conv.updatedAtLabel}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
