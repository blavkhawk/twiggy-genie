"use client";

import Image from "next/image";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { motion, useScroll, useTransform } from "framer-motion";
import {
  ArrowRight,
  Compass,
  Flame,
  Send,
  Sparkles,
  Wand2,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { HERO_PROMPT_CHIPS } from "@/lib/sample-data";

export function HeroSection() {
  const router = useRouter();
  const [craving, setCraving] = useState("");
  const sectionRef = useRef<HTMLElement | null>(null);

  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ["start start", "end start"],
  });
  const imageParallaxY = useTransform(scrollYProgress, [0, 1], [0, 44]);
  const badgeParallaxY = useTransform(scrollYProgress, [0, 1], [0, -24]);

  const handlePromptSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    router.push("/chat");
  };

  return (
    <section
      id="home"
      ref={sectionRef}
      className="relative overflow-x-clip pt-28 pb-16 sm:pt-36 sm:pb-24 lg:pt-40 lg:pb-28"
    >
      {/* Atmospheric burgundy & warm orange background glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_65%_55%_at_78%_30%,rgba(101,15,24,0.48),transparent_70%),radial-gradient(ellipse_55%_45%_at_18%_22%,rgba(255,107,36,0.12),transparent_65%),radial-gradient(ellipse_40%_30%_at_50%_95%,rgba(57,13,18,0.35),transparent_70%)]"
      />

      <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-12 px-5 sm:px-6 lg:grid-cols-12 lg:gap-10">
        {/* Left copy + interactive prompt preview */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: "easeOut" }}
          className="flex flex-col items-start lg:col-span-6"
        >
          <span className="inline-flex items-center gap-2 rounded-full border border-[#D6A45B]/30 bg-[#390D12]/55 px-3.5 py-1.5 text-[11px] font-semibold tracking-[0.2em] text-[#D6A45B] uppercase backdrop-blur-md">
            <Sparkles className="h-3.5 w-3.5 text-[#FF8A3D]" aria-hidden="true" />
            Your AI-Powered Food Companion
          </span>

          <h1 className="font-heading mt-6 text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-[4rem] lg:leading-[1.04]">
            Cravings meet{" "}
            <span className="bg-gradient-to-r from-[#FF6B24] via-[#FF8A3D] to-[#D6A45B] bg-clip-text text-transparent">
              intelligence.
            </span>
          </h1>

          <p className="font-heading mt-4 text-lg font-semibold tracking-wide text-[#D6A45B] sm:text-xl">
            Discover. Decide. Devour.
          </p>

          <p className="mt-4 max-w-xl text-base leading-relaxed text-[#B5ADB0] sm:text-lg">
            Meet Genie — your personal AI food companion. Tell us what
            you&apos;re craving, and let intelligence find the perfect meal for
            you.
          </p>

          {/* Interactive preview prompt box routing straight to the live AI workspace */}
          <form
            onSubmit={handlePromptSubmit}
            className="glass-surface mt-7 w-full max-w-xl rounded-2xl p-2 shadow-[0_20px_50px_-24px_rgba(255,107,36,0.35)] transition-colors focus-within:border-[#FF6B24]/50"
          >
            <div className="flex items-center gap-2">
              <label htmlFor="hero-craving-input" className="sr-only">
                What are you craving today?
              </label>
              <input
                id="hero-craving-input"
                type="text"
                value={craving}
                onChange={(e) => setCraving(e.target.value)}
                placeholder="What are you craving today?"
                autoComplete="off"
                className="min-h-11 w-full min-w-0 bg-transparent px-3.5 text-sm text-white placeholder:text-[#81787B] focus:outline-none sm:text-base"
              />
              <button
                type="submit"
                aria-label="Open Genie workspace with your craving"
                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B24] to-[#FF8A3D] text-[#080808] shadow-md transition hover:brightness-110 active:scale-95"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </form>

          {/* Suggested prompt chips */}
          <div
            aria-label="Suggested craving prompts"
            className="mt-3.5 flex flex-wrap gap-2"
          >
            {HERO_PROMPT_CHIPS.map((chip) => {
              const selected = craving === chip;
              return (
                <button
                  key={chip}
                  type="button"
                  onClick={() => setCraving(chip)}
                  className={`inline-flex min-h-8 items-center rounded-full border px-3 py-1 text-xs font-medium transition-all duration-200 ${
                    selected
                      ? "border-[#FF6B24]/70 bg-[#FF6B24]/15 text-[#FF8A3D]"
                      : "border-white/10 bg-white/[0.03] text-[#B5ADB0] hover:border-[#FF6B24]/40 hover:text-white"
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>

          {/* Primary & secondary CTAs */}
          <div className="mt-8 flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:items-center">
            <Button href="/chat" variant="primary" size="lg">
              Chat with Genie
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Button>
            <Button href="/restaurants" variant="secondary" size="lg">
              <Compass className="h-4 w-4 text-[#FF8A3D]" aria-hidden="true" />
              Explore Restaurants
            </Button>
          </div>
        </motion.div>

        {/* Right dramatic food visual */}
        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.7, delay: 0.1, ease: "easeOut" }}
          className="relative mx-auto w-full max-w-md lg:col-span-6 lg:max-w-lg"
        >
          {/* Warm glowing halo behind dish */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -inset-6 -z-10 rounded-[2.5rem] bg-[radial-gradient(circle_at_50%_45%,rgba(255,107,36,0.28),rgba(101,15,24,0.34)_45%,transparent_72%)] blur-2xl"
          />

          <motion.div
            style={{ y: imageParallaxY }}
            className="relative aspect-[4/5] w-full overflow-hidden rounded-[2rem] border border-white/[0.12] bg-[#111010] shadow-[0_32px_90px_-24px_rgba(0,0,0,0.95)]"
          >
            <Image
              src="/images/hero-platter.jpg"
              alt="Charred paneer tikka skewers over glowing embers with saffron biryani, garlic naan, and mint chutney on black volcanic slate"
              fill
              priority
              sizes="(max-width: 1023px) 92vw, 480px"
              className="object-cover"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#080808]/65 via-transparent to-[#390D12]/20"
            />
          </motion.div>

          {/* Subtle floating badges */}
          <motion.div
            style={{ y: badgeParallaxY }}
            className="glass-surface absolute top-5 -left-2 hidden items-center gap-2 rounded-2xl px-3.5 py-2.5 shadow-xl sm:flex sm:-left-6"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-xl bg-[#FF6B24]/20 text-[#FF8A3D]">
              <Wand2 className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-xs font-semibold text-white">
              AI-powered discovery
            </span>
          </motion.div>

          <motion.div
            style={{ y: badgeParallaxY }}
            className="glass-surface absolute -right-2 bottom-7 hidden items-center gap-2 rounded-2xl px-3.5 py-2.5 shadow-xl sm:flex sm:-right-5"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-xl bg-[#390D12] text-[#D6A45B]">
              <Flame className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-xs font-semibold text-white">
              Made for your cravings
            </span>
          </motion.div>

          {/* Minimal decorative warm ember accents */}
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -top-3 right-12 h-2 w-2 rounded-full bg-[#FF8A3D]/80 shadow-[0_0_16px_rgba(255,138,61,0.9)]"
          />
          <span
            aria-hidden="true"
            className="pointer-events-none absolute bottom-20 -left-3 h-2.5 w-2.5 rounded-full bg-[#D6A45B]/70 shadow-[0_0_14px_rgba(214,164,91,0.7)]"
          />
        </motion.div>
      </div>
    </section>
  );
}
