import { Sparkles } from "lucide-react";

interface ChatHeaderProps {
  title?: string;
  subtitle?: string;
}

export function ChatHeader({
  title = "Genie Assistant",
  subtitle = "Powered by Gemini & authenticated MCP tools",
}: ChatHeaderProps) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-3.5 sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_18px_rgba(255,107,36,0.35)]">
          <Sparkles className="h-4 w-4 text-white" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h1 className="font-heading truncate text-base font-bold text-white">
            {title}
          </h1>
          <p className="truncate text-[11px] text-[#81787B]">{subtitle}</p>
        </div>
      </div>

      <span className="hidden shrink-0 items-center gap-1.5 rounded-full border border-[#39B878]/35 bg-[#39B878]/10 px-2.5 py-1 text-[10px] font-semibold tracking-wider text-[#39B878] uppercase sm:inline-flex">
        <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[#39B878]" />
        Live
      </span>
    </div>
  );
}
