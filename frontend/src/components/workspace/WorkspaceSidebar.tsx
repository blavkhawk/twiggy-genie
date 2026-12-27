"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bookmark,
  Compass,
  Package,
  Plus,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import { LogoutButton } from "@/components/auth/LogoutButton";
import { ConversationHistory } from "@/components/workspace/ConversationHistory";
import { useAuth } from "@/components/providers/AuthProvider";
import type { ConversationListItem } from "@/types/workspace";

interface WorkspaceSidebarProps {
  onNewChat: () => void;
  conversations?: readonly ConversationListItem[];
  activeConversationId?: string | null;
  onSelectConversation?: (id: string) => void;
  onClose?: () => void;
  showCloseButton?: boolean;
}

const NAV_ITEMS = [
  {
    id: "chat",
    label: "Chat with Genie",
    href: "/chat",
    icon: Sparkles,
  },
  {
    id: "explore",
    label: "Explore Restaurants",
    href: "/restaurants",
    icon: Compass,
  },
  {
    id: "orders",
    label: "Orders",
    href: "/orders",
    icon: Package,
  },
  {
    id: "saved",
    label: "Saved Restaurants",
    href: "/saved",
    icon: Bookmark,
  },
  {
    id: "profile",
    label: "Profile",
    href: "/account",
    icon: UserRound,
  },
] as const;

export function WorkspaceSidebar({
  onNewChat,
  conversations = [],
  activeConversationId = null,
  onSelectConversation,
  onClose,
  showCloseButton = false,
}: WorkspaceSidebarProps) {
  const pathname = usePathname();
  const { user, isLoading } = useAuth();
  const initial = user?.email?.charAt(0).toUpperCase() || "G";

  return (
    <aside
      aria-label="Workspace navigation"
      className="flex h-full flex-col border-r border-white/[0.07] bg-[#0B0A0A]"
    >
      {/* Brand header */}
      <div className="flex items-center justify-between gap-2 px-4 pt-4 pb-3">
        <Link href="/" className="inline-flex min-w-0 items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_20px_rgba(255,107,36,0.4)]">
            <Sparkles className="h-4 w-4 text-white" aria-hidden="true" />
          </span>
          <span className="font-heading truncate text-lg font-bold tracking-tight text-white">
            Twiggy <span className="text-[#FF8A3D]">Genie</span>
          </span>
        </Link>

        {showCloseButton && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation sidebar"
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-white/10 text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* New Chat action */}
      <div className="px-3 pb-4">
        <button
          type="button"
          onClick={() => {
            onNewChat();
            onClose?.();
          }}
          className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-xl border border-[#FF6B24]/35 bg-gradient-to-r from-[#FF6B24]/18 to-[#390D12]/50 px-3.5 text-sm font-semibold text-white transition hover:border-[#FF6B24]/65 hover:from-[#FF6B24]/25"
        >
          <Plus className="h-4 w-4 text-[#FF8A3D]" aria-hidden="true" />
          New Chat
        </button>
      </div>

      {/* Main workspace navigation */}
      <nav aria-label="Workspace sections" className="px-2.5">
        <ul className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive =
              pathname === item.href ||
              (item.href !== "/chat" && pathname.startsWith(`${item.href}/`));

            return (
              <li key={item.id}>
                <Link
                  href={item.href}
                  onClick={onClose}
                  aria-current={isActive ? "page" : undefined}
                  className={`relative flex min-h-10 items-center gap-2.5 rounded-xl px-3 text-xs font-medium transition ${
                    isActive
                      ? "border border-[#FF6B24]/30 bg-[#FF6B24]/12 text-white"
                      : "border border-transparent text-[#B5ADB0] hover:bg-white/[0.05] hover:text-white"
                  }`}
                >
                  {isActive && (
                    <span
                      aria-hidden="true"
                      className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-[#FF6B24]"
                    />
                  )}
                  <Icon
                    className={`h-4 w-4 ${isActive ? "text-[#FF8A3D]" : ""}`}
                    aria-hidden="true"
                  />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Conversation history (empty state until integration) */}
      <div className="workspace-scroll mt-6 min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-2.5">
        <ConversationHistory
          conversations={conversations}
          activeConversationId={activeConversationId}
          onSelect={(id) => {
            onSelectConversation?.(id);
            onClose?.();
          }}
        />
      </div>

      {/* Bottom user profile & logout */}
      <div className="border-t border-white/[0.07] p-3">
        {isLoading ? (
          <div className="h-12 animate-pulse rounded-2xl bg-white/[0.05]" />
        ) : (
          <div className="space-y-2.5">
            <Link
              href="/account"
              onClick={onClose}
              className="flex items-center gap-2.5 rounded-2xl border border-white/[0.06] bg-white/[0.03] p-2.5 transition hover:border-[#FF6B24]/35 hover:bg-white/[0.06]"
            >
              <span
                aria-hidden="true"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#FF6B24] to-[#650F18] text-xs font-bold text-white"
              >
                {initial}
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">
                  {user?.email || "Authenticated User"}
                </p>
                <p className="truncate text-[11px] text-[#81787B]">
                  View profile
                </p>
              </div>
            </Link>
            <LogoutButton variant="ghost" size="sm" className="w-full justify-center" />
          </div>
        )}
      </div>
    </aside>
  );
}
