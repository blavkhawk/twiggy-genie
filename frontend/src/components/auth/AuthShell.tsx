import Image from "next/image";
import Link from "next/link";
import { ArrowLeft, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

interface AuthShellProps {
  imageSrc: string;
  imageAlt: string;
  headline: string;
  supportingText: string;
  children: ReactNode;
}

export function AuthShell({
  imageSrc,
  imageAlt,
  headline,
  supportingText,
  children,
}: AuthShellProps) {
  return (
    <div className="min-h-screen bg-[#080808] text-white lg:grid lg:grid-cols-12">
      {/* Left visual storytelling panel */}
      <div className="relative flex min-h-[260px] flex-col justify-between overflow-hidden bg-[#111010] p-6 sm:p-8 lg:col-span-6 lg:min-h-screen lg:p-12">
        <Image
          src={imageSrc}
          alt={imageAlt}
          fill
          priority
          sizes="(max-width: 1023px) 100vw, 50vw"
          className="object-cover"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-br from-[#390D12]/88 via-[#080808]/68 to-[#650F18]/70"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_bottom_left,rgba(255,107,36,0.22),transparent_60%)]"
        />

        <div className="relative z-10 flex items-center justify-between gap-4">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_24px_rgba(255,107,36,0.45)]">
              <Sparkles className="h-4 w-4 text-white" aria-hidden="true" />
            </span>
            <span className="font-heading text-xl font-bold tracking-tight text-white">
              Twiggy <span className="text-[#FF8A3D]">Genie</span>
            </span>
          </Link>

          <Link
            href="/"
            className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/15 bg-[#080808]/50 px-3.5 text-xs font-medium text-white backdrop-blur-md transition hover:border-[#FF6B24]/50 hover:text-[#FF8A3D]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Home
          </Link>
        </div>

        <div className="relative z-10 mt-10 max-w-lg lg:mt-0">
          <p className="text-xs font-semibold tracking-[0.2em] text-[#D6A45B] uppercase">
            AI Food Companion
          </p>
          <h2 className="font-heading mt-3 text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-[2.6rem] lg:leading-[1.1]">
            {headline}
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-[#E3DCDE] sm:text-base">
            {supportingText}
          </p>
        </div>
      </div>

      {/* Right glass form panel */}
      <main
        id="main-content"
        className="relative flex items-center justify-center px-5 py-12 sm:px-8 lg:col-span-6 lg:px-12 lg:py-16"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_right,rgba(255,107,36,0.08),transparent_55%)]"
        />
        <div className="glass-surface w-full max-w-md rounded-3xl p-6 shadow-[0_28px_80px_-28px_rgba(0,0,0,0.95)] sm:p-8">
          {children}
        </div>
      </main>
    </div>
  );
}
