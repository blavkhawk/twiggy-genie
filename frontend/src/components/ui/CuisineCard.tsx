"use client";

import Image from "next/image";
import Link from "next/link";
import { motion } from "framer-motion";
import type { CuisineItem } from "@/types/landing";

interface CuisineCardProps {
  cuisine: CuisineItem;
  index: number;
}

export function CuisineCard({ cuisine, index }: CuisineCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.2 }}
      transition={{ duration: 0.45, delay: index * 0.05, ease: "easeOut" }}
      className="min-w-[200px] shrink-0 snap-start sm:min-w-0 sm:shrink"
    >
      <Link
        href="#trending"
        className="group relative block aspect-[4/3] overflow-hidden rounded-2xl border border-white/[0.08] bg-[#111010] transition-all duration-300 hover:border-[#FF6B24]/50 hover:shadow-[0_18px_40px_-18px_rgba(255,107,36,0.45)]"
      >
        <Image
          src={cuisine.imageSrc}
          alt={cuisine.imageAlt}
          fill
          sizes="(max-width: 639px) 220px, (max-width: 1023px) 33vw, 18vw"
          className="object-cover transition-transform duration-500 ease-out group-hover:scale-108"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#080808]/95 via-[#080808]/35 to-[#390D12]/15 transition-opacity duration-300 group-hover:via-[#080808]/25"
        />
        <div className="absolute inset-x-0 bottom-0 flex items-end justify-between p-4">
          <h3 className="font-heading text-lg font-semibold text-white transition-colors group-hover:text-[#FF8A3D]">
            {cuisine.name}
          </h3>
          <span
            aria-hidden="true"
            className="h-1.5 w-1.5 rounded-full bg-[#FF6B24] opacity-70 transition-all duration-300 group-hover:scale-125 group-hover:opacity-100"
          />
        </div>
      </Link>
    </motion.div>
  );
}
