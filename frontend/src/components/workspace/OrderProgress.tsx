import { Circle } from "lucide-react";
import { ORDER_PROGRESS_STEPS } from "@/types/workspace";

interface OrderProgressProps {
  /** Index of the active step (null = inactive initial session state). */
  activeStepIndex?: number | null;
}

export function OrderProgress({ activeStepIndex = null }: OrderProgressProps) {
  return (
    <div className="space-y-3">
      <h3 className="text-[11px] font-semibold tracking-[0.16em] text-[#81787B] uppercase">
        Order Progress
      </h3>
      <ol className="space-y-2.5">
        {ORDER_PROGRESS_STEPS.map((step, idx) => {
          const isActive = activeStepIndex !== null && idx === activeStepIndex;
          const isDone = activeStepIndex !== null && idx < activeStepIndex;
          return (
            <li key={step.key} className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[10px] font-semibold ${
                  isDone
                    ? "border-[#39B878]/60 bg-[#39B878]/15 text-[#39B878]"
                    : isActive
                      ? "border-[#FF6B24] bg-[#FF6B24]/20 text-[#FF8A3D]"
                      : "border-white/12 bg-white/[0.02] text-[#81787B]"
                }`}
              >
                {isDone ? "✓" : <Circle className="h-2 w-2 fill-current" />}
              </span>
              <span
                className={`text-xs ${
                  isActive
                    ? "font-semibold text-white"
                    : isDone
                      ? "text-[#B5ADB0]"
                      : "text-[#81787B]"
                }`}
              >
                {step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
