import Link from "next/link";
import { ArrowLeft, Sparkles } from "lucide-react";

export default function ComingSoonPage() {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#080808] px-6 py-24 text-center">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(101,15,24,0.45),transparent_60%)]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-1/3 left-1/2 h-80 w-80 -translate-x-1/2 rounded-full bg-[#FF6B24]/15 blur-3xl"
      />

      <div className="glass-surface relative z-10 max-w-lg rounded-3xl p-8 shadow-2xl sm:p-10">
        <div className="mx-auto mb-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#FF6B24] to-[#650F18] shadow-lg shadow-[#FF6B24]/25">
          <Sparkles className="h-6 w-6 text-white" aria-hidden="true" />
        </div>

        <p className="mb-3 text-xs font-semibold tracking-[0.2em] text-[#D6A45B] uppercase">
          Stage 6.2.1 Preview
        </p>
        <h1 className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Arriving in the next stage.
        </h1>
        <p className="mt-4 text-sm leading-relaxed text-[#B5ADB0] sm:text-base">
          This landing page preview does not include live authentication, the
          Genie chat workspace, or restaurant detail views yet. Those flows are
          planned for Stage 6.2.2 and subsequent frontend stages.
        </p>

        <div className="mt-8 flex justify-center">
          <Link
            href="/"
            className="inline-flex min-h-11 items-center gap-2 rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-6 py-3 text-sm font-semibold text-[#080808] transition hover:brightness-110"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Home
          </Link>
        </div>
      </div>
    </div>
  );
}
