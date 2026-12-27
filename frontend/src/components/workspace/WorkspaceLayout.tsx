"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChatWorkspace } from "@/components/workspace/ChatWorkspace";
import { SmartOrderPanel } from "@/components/workspace/SmartOrderPanel";
import { WorkspaceHeader } from "@/components/workspace/WorkspaceHeader";
import { WorkspaceSidebar } from "@/components/workspace/WorkspaceSidebar";
import { useAuth } from "@/components/providers/AuthProvider";
import { useCart } from "@/components/providers/CartProvider";
import { readSSEStream, type ParsedSSEEvent } from "@/lib/sse";
import type {
  ConversationListItem,
  ToolActivityItem,
  WorkspaceMessage,
} from "@/types/workspace";

const CART_MUTATING_TOOLS = new Set(["add_to_cart", "place_order"]);
const SIDE_EFFECT_TOOLS = new Set(["add_to_cart", "place_order", "cancel_order"]);

function timeLabel(): string {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function makeId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export function WorkspaceLayout() {
  const { refreshSession } = useAuth();
  const { itemCount, refreshCart } = useCart();

  const [navOpen, setNavOpen] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState<WorkspaceMessage[]>([]);
  const [conversations, setConversations] = useState<ConversationListItem[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    null
  );
  const [isStreaming, setIsStreaming] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const sendingRef = useRef(false);
  const navDrawerRef = useRef<HTMLDivElement | null>(null);
  const cartDrawerRef = useRef<HTMLDivElement | null>(null);
  const lastFocusedBeforeDrawerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!navOpen && !cartOpen) {
      lastFocusedBeforeDrawerRef.current?.focus();
      lastFocusedBeforeDrawerRef.current = null;
      return;
    }

    if (!lastFocusedBeforeDrawerRef.current && document.activeElement instanceof HTMLElement) {
      lastFocusedBeforeDrawerRef.current = document.activeElement;
    }

    const drawerEl = navOpen ? navDrawerRef.current : cartDrawerRef.current;
    const focusTarget = drawerEl?.querySelector<HTMLElement>(
      'button[aria-label^="Close"], button, a[href]'
    );
    focusTarget?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setNavOpen(false);
        setCartOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navOpen, cartOpen]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const updateAssistant = useCallback(
    (
      assistantMsgId: string,
      updater: (msg: WorkspaceMessage) => WorkspaceMessage
    ) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantMsgId ? updater(m) : m))
      );
    },
    []
  );

  const handleStop = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const handleNewChat = useCallback(() => {
    abortRef.current?.abort();
    setDraft("");
    setMessages([]);
    setActiveConversationId(null);
    setIsStreaming(false);
    sendingRef.current = false;
  }, []);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || sendingRef.current) return;

      sendingRef.current = true;
      setIsStreaming(true);
      setDraft("");

      const now = timeLabel();
      const userMsgId = makeId("u");
      const assistantMsgId = makeId("a");

      setMessages((prev) => [
        ...prev,
        { id: userMsgId, role: "user", content: text, timestamp: now },
        {
          id: assistantMsgId,
          role: "assistant",
          content: "",
          timestamp: now,
          isStreaming: true,
          toolActivities: [],
        },
      ]);

      const controller = new AbortController();
      abortRef.current = controller;
      const requestStartPerf = performance.now();
      let firstSseCaptured = false;
      let firstDeltaCaptured = false;
      let completedSideEffectTool: string | null = null;

      const handleSSEEvent = (ev: ParsedSSEEvent) => {
        const d = ev.data;
        const nowPerf = performance.now();

        if (!firstSseCaptured) {
          firstSseCaptured = true;
          const firstSseMs = Math.max(0, nowPerf - requestStartPerf);
          updateAssistant(assistantMsgId, (m) => ({
            ...m,
            timings: { ...m.timings, firstSseMs },
          }));
        }

        switch (ev.event) {
          case "conversation_started": {
            const cid =
              typeof d.conversation_id === "string" ? d.conversation_id : null;
            if (cid) {
              setActiveConversationId(cid);
              setConversations((prev) => {
                if (prev.some((c) => c.id === cid)) return prev;
                const title = text.length > 38 ? `${text.slice(0, 35)}...` : text;
                return [{ id: cid, title, updatedAtLabel: "Just now" }, ...prev];
              });
            }
            break;
          }

          case "assistant_delta": {
            const delta = typeof d.delta === "string" ? d.delta : "";
            if (delta) {
              const recordFirstDelta = !firstDeltaCaptured;
              if (recordFirstDelta) firstDeltaCaptured = true;
              const firstDeltaMs = recordFirstDelta
                ? Math.max(0, nowPerf - requestStartPerf)
                : undefined;

              updateAssistant(assistantMsgId, (m) => ({
                ...m,
                content: m.content + delta,
                ...(recordFirstDelta
                  ? { timings: { ...m.timings, firstDeltaMs } }
                  : {}),
              }));
            }
            break;
          }

          case "tool_call_started": {
            const toolName =
              typeof d.tool_name === "string" ? d.tool_name : "tool";
            const item: ToolActivityItem = {
              id: makeId("tc"),
              toolName,
              status: "running",
              startedAtPerf: nowPerf,
              arguments:
                d.arguments && typeof d.arguments === "object"
                  ? (d.arguments as Record<string, unknown>)
                  : undefined,
            };
            updateAssistant(assistantMsgId, (m) => ({
              ...m,
              toolActivities: [...(m.toolActivities ?? []), item],
            }));
            break;
          }

          case "tool_call_completed": {
            const toolName =
              typeof d.tool_name === "string" ? d.tool_name : "tool";
            const summary =
              d.result_summary && typeof d.result_summary === "object"
                ? (d.result_summary as Record<string, unknown>)
                : undefined;

            if (SIDE_EFFECT_TOOLS.has(toolName)) {
              completedSideEffectTool = toolName;
            }

            updateAssistant(assistantMsgId, (m) => {
              const list = [...(m.toolActivities ?? [])];
              let idx = -1;
              for (let i = list.length - 1; i >= 0; i--) {
                if (list[i].toolName === toolName && list[i].status === "running") {
                  idx = i;
                  break;
                }
              }
              if (idx !== -1) {
                const startedAt = list[idx].startedAtPerf;
                list[idx] = {
                  ...list[idx],
                  status: "completed",
                  resultSummary: summary,
                  durationMs:
                    startedAt !== undefined ? Math.max(0, nowPerf - startedAt) : undefined,
                };
              } else {
                list.push({
                  id: makeId("tc"),
                  toolName,
                  status: "completed",
                  resultSummary: summary,
                });
              }
              return { ...m, toolActivities: list };
            });

            // Sync authoritative backend cart ONLY for mutating tools.
            if (CART_MUTATING_TOOLS.has(toolName)) {
              void refreshCart();
            }
            break;
          }

          case "tool_call_failed": {
            const toolName =
              typeof d.tool_name === "string" ? d.tool_name : "tool";
            const status = d.status === "blocked" ? "blocked" : "failed";
            const errorCode =
              typeof d.error_code === "string" ? d.error_code : null;
            const message = typeof d.message === "string" ? d.message : null;
            const actionHint =
              typeof d.action_hint === "string" ? d.action_hint : null;

            updateAssistant(assistantMsgId, (m) => {
              const list = [...(m.toolActivities ?? [])];
              let idx = -1;
              for (let i = list.length - 1; i >= 0; i--) {
                if (list[i].toolName === toolName && list[i].status === "running") {
                  idx = i;
                  break;
                }
              }
              if (idx !== -1) {
                const startedAt = list[idx].startedAtPerf;
                list[idx] = {
                  ...list[idx],
                  status,
                  errorCode,
                  message,
                  actionHint,
                  durationMs:
                    startedAt !== undefined ? Math.max(0, nowPerf - startedAt) : undefined,
                };
              } else {
                list.push({
                  id: makeId("tc"),
                  toolName,
                  status,
                  errorCode,
                  message,
                  actionHint,
                });
              }
              return { ...m, toolActivities: list };
            });
            break;
          }

          case "clarification_required": {
            updateAssistant(assistantMsgId, (m) => ({
              ...m,
              clarificationRequired: true,
            }));
            break;
          }

          case "confirmation_required": {
            const stage =
              d.stage === "additional"
                ? "additional"
                : d.stage === "initial"
                  ? "initial"
                  : "none";
            updateAssistant(assistantMsgId, (m) => ({
              ...m,
              confirmationNotice: {
                stage,
                requiresAdditionalConfirmation: Boolean(
                  d.requires_additional_confirmation
                ),
                previewTotal:
                  d.preview_total !== undefined && d.preview_total !== null
                    ? String(d.preview_total)
                    : null,
                expiresAt:
                  typeof d.expires_at === "string" ? d.expires_at : null,
                warnings: Array.isArray(d.warnings)
                  ? d.warnings.map((w) => String(w))
                  : undefined,
                message: typeof d.message === "string" ? d.message : null,
              },
            }));
            break;
          }

          case "order_placed": {
            const orderId =
              typeof d.order_id === "string" ? d.order_id : "";
            if (orderId) {
              completedSideEffectTool = "place_order";
              updateAssistant(assistantMsgId, (m) => ({
                ...m,
                orderPlaced: {
                  orderId,
                  status: typeof d.status === "string" ? d.status : "PLACED",
                  total:
                    d.total !== undefined && d.total !== null
                      ? String(d.total)
                      : null,
                },
              }));
              void refreshCart();
            }
            break;
          }

          case "assistant_completed": {
            const finalText =
              typeof d.message === "string" ? d.message : "";
            const totalMs = Math.max(0, nowPerf - requestStartPerf);
            updateAssistant(assistantMsgId, (m) => ({
              ...m,
              content: m.content || finalText,
              isStreaming: false,
              timings: { ...m.timings, totalMs },
            }));
            break;
          }

          case "error": {
            const msg =
              typeof d.message === "string"
                ? d.message
                : "Something went wrong while communicating with Genie.";
            const totalMs = Math.max(0, nowPerf - requestStartPerf);
            const blockedReason = completedSideEffectTool
              ? `Retry disabled because "${completedSideEffectTool}" already completed in this turn. Please check your cart or order panel before sending again.`
              : null;
            updateAssistant(assistantMsgId, (m) => ({
              ...m,
              isStreaming: false,
              errorMessage: msg,
              retryPrompt: blockedReason ? null : text,
              retryBlockedReason: blockedReason,
              timings: { ...m.timings, totalMs },
            }));
            break;
          }

          default:
            break;
        }
      };

      try {
        const res = await fetch("/api/chat/stream", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          credentials: "same-origin",
          body: JSON.stringify({
            conversation_id: activeConversationId,
            message: text,
          }),
          signal: controller.signal,
        });

        if (res.status === 401) {
          await refreshSession();
          updateAssistant(assistantMsgId, (m) => ({
            ...m,
            isStreaming: false,
            errorMessage: "Your session has expired. Please sign in again.",
          }));
          return;
        }

        if (!res.ok || !res.body) {
          const errBody = (await res.json().catch(() => null)) as {
            error?: unknown;
          } | null;
          const msg =
            errBody && typeof errBody.error === "string"
              ? errBody.error
              : "Could not reach Genie right now. Please try again.";
          updateAssistant(assistantMsgId, (m) => ({
            ...m,
            isStreaming: false,
            errorMessage: msg,
            retryPrompt: text,
          }));
          return;
        }

        await readSSEStream(res.body, handleSSEEvent, controller.signal);

        const endTotalMs = Math.max(0, performance.now() - requestStartPerf);
        updateAssistant(assistantMsgId, (m) =>
          m.isStreaming
            ? {
                ...m,
                isStreaming: false,
                timings: { ...m.timings, totalMs: m.timings?.totalMs ?? endTotalMs },
              }
            : m
        );
      } catch (err: unknown) {
        const endTotalMs = Math.max(0, performance.now() - requestStartPerf);
        if (controller.signal.aborted) {
          updateAssistant(assistantMsgId, (m) => ({
            ...m,
            isStreaming: false,
            interrupted: true,
            timings: { ...m.timings, totalMs: endTotalMs },
          }));
          return;
        }
        const msg =
          err instanceof Error && err.message
            ? "Connection interrupted while receiving Genie's response."
            : "Network error while chatting with Genie.";
        const blockedReason = completedSideEffectTool
          ? `Retry disabled because "${completedSideEffectTool}" already completed before the connection dropped. Please check your cart or order panel first.`
          : null;
        updateAssistant(assistantMsgId, (m) => ({
          ...m,
          isStreaming: false,
          errorMessage: msg,
          retryPrompt: blockedReason ? null : text,
          retryBlockedReason: blockedReason,
          timings: { ...m.timings, totalMs: endTotalMs },
        }));
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        sendingRef.current = false;
        setIsStreaming(false);
      }
    },
    [activeConversationId, updateAssistant, refreshCart, refreshSession]
  );

  const handleSend = () => {
    void sendMessage(draft);
  };

  const handleRetry = (prompt: string) => {
    void sendMessage(prompt);
  };

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-[#080808] text-white">
      <WorkspaceHeader
        onOpenNav={() => setNavOpen(true)}
        onOpenCart={() => setCartOpen(true)}
        cartItemCount={itemCount}
      />

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div className="hidden w-[260px] shrink-0 lg:block">
          <WorkspaceSidebar
            onNewChat={handleNewChat}
            conversations={conversations}
            activeConversationId={activeConversationId}
          />
        </div>

        <ChatWorkspace
          draft={draft}
          onDraftChange={setDraft}
          onSend={handleSend}
          onStop={handleStop}
          onRetry={handleRetry}
          isStreaming={isStreaming}
          onOpenCartDrawer={() => setCartOpen(true)}
          messages={messages}
        />

        <div className="hidden w-[340px] shrink-0 xl:block">
          <SmartOrderPanel />
        </div>
      </div>

      {/* Mobile navigation slide-over drawer */}
      <AnimatePresence>
        {navOpen && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <motion.button
              type="button"
              aria-label="Dismiss navigation drawer"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={() => setNavOpen(false)}
              className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            />
            <motion.div
              ref={navDrawerRef}
              role="dialog"
              aria-modal="true"
              aria-label="Workspace navigation"
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              className="relative h-full w-[272px] max-w-[85vw] shadow-2xl"
            >
              <WorkspaceSidebar
                onNewChat={handleNewChat}
                conversations={conversations}
                activeConversationId={activeConversationId}
                showCloseButton
                onClose={() => setNavOpen(false)}
              />
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* Mobile & tablet cart slide-over drawer */}
      <AnimatePresence>
        {cartOpen && (
          <div className="fixed inset-0 z-50 xl:hidden">
            <motion.button
              type="button"
              aria-label="Dismiss cart panel"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={() => setCartOpen(false)}
              className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            />
            <motion.div
              ref={cartDrawerRef}
              role="dialog"
              aria-modal="true"
              aria-label="Smart Order Panel"
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              className="absolute inset-y-0 right-0 h-full w-[340px] max-w-[90vw] shadow-2xl"
            >
              <SmartOrderPanel
                showCloseButton
                onClose={() => setCartOpen(false)}
              />
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
