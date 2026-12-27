"use client";

import { motion } from "framer-motion";
import { ShieldCheck, SlidersHorizontal, Sparkles } from "lucide-react";
import { SectionHeading } from "@/components/ui/SectionHeading";
import { WHY_TWIGGY_FEATURES } from "@/lib/sample-data";
import type { FeatureItem } from "@/types/landing";

function FeatureIcon({ name }: { name: FeatureItem["icon"] }) {
  if (name === "sparkles") {
    return <Sparkles className="h-5 w-5 text-[#FF8A3D]" aria-hidden="true" />;
  }
  if (name === "sliders") {
    return (
      <SlidersHorizontal className="h-5 w-5 text-[#D6A45B]" aria-hidden="true" />
    );
  }
  return <ShieldCheck className="h-5 w-5 text-[#39B878]" aria-hidden="true" />;
}

export function WhyTwiggy() {
  return (
    <section
      id="why-twiggy"
      aria-labelledby="why-twiggy-heading"
      className="relative py-20 sm:py-24 lg:py-28"
    >
      <div className="mx-auto max-w-6xl px-5 sm:px-6">
        <SectionHeading
          id="why-twiggy-heading"
          eyebrow="Why Twiggy Genie"
          title="More than just ordering food."
          description="Thoughtful discovery paired with transparent previews and explicit order confirmation."
          align="center"
        />

        <div className="mt-14 grid grid-cols-1 gap-6 md:grid-cols-3">
          {WHY_TWIGGY_FEATURES.map((feature, idx) => (
            <motion.article
              key={feature.id}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.5, delay: idx * 0.08, ease: "easeOut" }}
              className="glass-surface group relative flex flex-col gap-5 rounded-3xl p-7 transition-all duration-300 hover:-translate-y-1 hover:border-[#FF6B24]/35 hover:shadow-[0_22px_45px_-22px_rgba(255,107,36,0.3)]"
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/10 bg-gradient-to-br from-[#390D12]/80 to-[#111010] shadow-inner transition-transform duration-300 group-hover:scale-105">
                <FeatureIcon name={feature.icon} />
              </div>

              <div className="space-y-2.5">
                <h3 className="font-heading text-xl font-bold text-white">
                  {feature.title}
                </h3>
                <p className="text-sm leading-relaxed text-[#B5ADB0] sm:text-[0.95rem]">
                  {feature.description}
                </p>
              </div>
            </motion.article>
          ))}
        </div>
      </div>
    </section>
  );
}
