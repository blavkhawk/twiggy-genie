"use client";

import { motion } from "framer-motion";
import { CheckCircle2, Compass, MessageSquareText } from "lucide-react";
import { SectionHeading } from "@/components/ui/SectionHeading";
import { HOW_IT_WORKS_STEPS } from "@/lib/sample-data";
import type { HowItWorksStep } from "@/types/landing";

function StepIcon({ name }: { name: HowItWorksStep["icon"] }) {
  if (name === "message") {
    return (
      <MessageSquareText className="h-5 w-5 text-[#FF8A3D]" aria-hidden="true" />
    );
  }
  if (name === "compass") {
    return <Compass className="h-5 w-5 text-[#D6A45B]" aria-hidden="true" />;
  }
  return <CheckCircle2 className="h-5 w-5 text-[#39B878]" aria-hidden="true" />;
}

export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-it-works-heading"
      className="relative border-t border-white/[0.06] bg-gradient-to-b from-[#0C0A0B] via-[#120A0C] to-[#080808] py-20 sm:py-24 lg:py-28"
    >
      <div className="mx-auto max-w-6xl px-5 sm:px-6">
        <SectionHeading
          id="how-it-works-heading"
          eyebrow="How It Works"
          title="Three effortless steps to dinner."
          description="From craving to confirmed order — clear at every step."
          align="center"
        />

        <div className="relative mt-16">
          {/* Subtle connecting line across desktop columns */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-9 right-[16%] left-[16%] hidden h-px bg-gradient-to-r from-[#FF6B24]/50 via-[#D6A45B]/50 to-[#39B878]/50 md:block"
          />

          <ol className="relative grid grid-cols-1 gap-10 md:grid-cols-3 md:gap-8">
            {HOW_IT_WORKS_STEPS.map((step, idx) => (
              <motion.li
                key={step.number}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true, amount: 0.25 }}
                transition={{
                  duration: 0.5,
                  delay: idx * 0.1,
                  ease: "easeOut",
                }}
                className="flex flex-col items-center text-center"
              >
                <div className="relative mb-6 flex h-18 w-18 items-center justify-center rounded-full border border-white/12 bg-[#111010] shadow-[0_14px_35px_-14px_rgba(255,107,36,0.45)]">
                  <StepIcon name={step.icon} />
                  <span className="font-heading absolute -top-2 -right-2 rounded-full border border-[#FF6B24]/40 bg-[#080808] px-2 py-0.5 text-[11px] font-bold text-[#FF8A3D]">
                    {step.number}
                  </span>
                </div>

                <h3 className="font-heading text-xl font-bold text-white">
                  {step.title}
                </h3>
                <p className="mt-2.5 max-w-xs text-sm leading-relaxed text-[#B5ADB0]">
                  {step.description}
                </p>
              </motion.li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
