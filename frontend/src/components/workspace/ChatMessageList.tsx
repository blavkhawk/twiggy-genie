"use client";

import { AssistantMessage } from "@/components/workspace/AssistantMessage";
import { UserMessage } from "@/components/workspace/UserMessage";
import type { WorkspaceMessage } from "@/types/workspace";

interface ChatMessageListProps {
  messages: readonly WorkspaceMessage[];
  onRetry?: (prompt: string) => void;
  onOpenCartPanel?: () => void;
}

function buildStatusAnnouncement(
  messages: readonly WorkspaceMessage[]
): string {
  const last = messages[messages.length - 1];
  if (!last || last.role !== "assistant") return "";
  if (last.isStreaming) {
    const running = (last.toolActivities ?? []).find(
      (t) => t.status === "running"
    );
    return running
      ? `Genie is running ${running.toolName.replaceAll("_", " ")}.`
      : "Genie is responding.";
  }
  if (last.orderPlaced) {
    return `Order placed. Status ${last.orderPlaced.status}.`;
  }
  if (last.confirmationNotice) {
    return last.confirmationNotice.requiresAdditionalConfirmation
      ? "Additional high-value confirmation required in the cart panel."
      : "Order confirmation required in the cart panel.";
  }
  if (last.errorMessage) {
    return `Error: ${last.errorMessage}`;
  }
  if (last.interrupted) {
    return "Response stopped.";
  }
  if (last.content) {
    return "Genie finished responding.";
  }
  return "";
}

export function ChatMessageList({
  messages,
  onRetry,
  onOpenCartPanel,
}: ChatMessageListProps) {
  const announcement = buildStatusAnnouncement(messages);

  return (
    <>
      {/* Coarse turn-level live region prevents screen-reader spam on every streaming delta. */}
      <div role="status" aria-live="polite" aria-atomic="true" className="sr-only">
        {announcement}
      </div>

      <div
        role="log"
        aria-live="off"
        aria-label="Conversation messages"
        className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6 sm:px-6"
      >
        {messages.map((msg) =>
          msg.role === "user" ? (
            <UserMessage
              key={msg.id}
              content={msg.content}
              timestamp={msg.timestamp}
            />
          ) : (
            <AssistantMessage
              key={msg.id}
              message={msg}
              onRetry={onRetry}
              onOpenCartPanel={onOpenCartPanel}
            />
          )
        )}
      </div>
    </>
  );
}
