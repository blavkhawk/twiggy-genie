"use client";

import Image from "next/image";
import { motion } from "framer-motion";
import { ArrowUpRight, Clock, Star } from "lucide-react";
import { Button } from "@/components/ui/Button";
import type { SampleRestaurant } from "@/types/landing";

interface RestaurantCardProps {
  restaurant: SampleRestaurant;
  index: number;
}

export function RestaurantCard({ restaurant, index }: RestaurantCardProps) {
  return (
    <motion.article
      initial={{ opacity: 0, y: 20 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.2 }}
      transition={{ duration: 0.5, delay: index * 0.08, ease: "easeOut" }}
      className="group relative flex h-full flex-col overflow-hidden rounded-3xl border border-white/[0.08] bg-[#111010] transition-all duration-300 hover:-translate-y-1 hover:border-[#FF6B24]/40 hover:shadow-[0_24px_50px_-20px_rgba(255,107,36,0.28)]"
    >
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#191516]">
        <Image
          src={restaurant.imageSrc}
          alt={restaurant.imageAlt}
          fill
          sizes="(max-width: 767px) 100vw, (max-width: 1023px) 50vw, 33vw"
          className="object-cover transition-transform duration-500 ease-out group-hover:scale-105"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#111010] via-[#111010]/20 to-transparent"
        />
        <span className="absolute top-3.5 left-3.5 rounded-full border border-[#D6A45B]/40 bg-[#080808]/80 px-2.5 py-1 text-[11px] font-semibold tracking-wider text-[#D6A45B] uppercase backdrop-blur-md">
          Sample Data
        </span>
        <span
          aria-label={`Rated ${restaurant.rating} out of 5`}
          className="absolute top-3.5 right-3.5 inline-flex items-center gap-1 rounded-full border border-white/15 bg-[#080808]/80 px-2.5 py-1 text-xs font-semibold text-white backdrop-blur-md"
        >
          <Star
            className="h-3.5 w-3.5 fill-[#D6A45B] text-[#D6A45B]"
            aria-hidden="true"
          />
          {restaurant.rating.toFixed(1)}
        </span>
      </div>

      <div className="flex flex-1 flex-col gap-4 p-5 sm:p-6">
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2 text-xs text-[#B5ADB0]">
            <span className="font-medium text-[#FF8A3D]">{restaurant.cuisine}</span>
            <span className="font-medium text-[#D6A45B]">{restaurant.priceBand}</span>
          </div>
          <h3 className="font-heading text-xl font-bold text-white transition-colors group-hover:text-[#FF8A3D]">
            {restaurant.name}
          </h3>
          <p className="text-sm leading-relaxed text-[#81787B]">
            {restaurant.tagline}
          </p>
        </div>

        <div className="mt-auto flex items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#B5ADB0]">
            <Clock className="h-3.5 w-3.5 text-[#39B878]" aria-hidden="true" />
            {restaurant.etaEstimate}
          </span>

          <Button
            href="/coming-soon"
            variant="secondary"
            size="sm"
            aria-label={`View Restaurant ${restaurant.name} (preview placeholder)`}
            className="border-white/12 px-4 text-xs"
          >
            View Restaurant
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </motion.article>
  );
}
