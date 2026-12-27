import type { ReactNode } from "react";

interface SectionHeadingProps {
  id?: string;
  eyebrow?: string;
  title: string;
  description?: string;
  align?: "left" | "center";
  badge?: ReactNode;
}

export function SectionHeading({
  id,
  eyebrow,
  title,
  description,
  align = "left",
  badge,
}: SectionHeadingProps) {
  const isCenter = align === "center";

  return (
    <div
      className={`flex flex-col gap-3 ${
        isCenter ? "mx-auto max-w-2xl items-center text-center" : "max-w-2xl items-start text-left"
      }`}
    >
      {(eyebrow || badge) && (
        <div className="flex flex-wrap items-center gap-2.5">
          {eyebrow && (
            <p className="text-xs font-semibold tracking-[0.2em] text-[#FF8A3D] uppercase">
              {eyebrow}
            </p>
          )}
          {badge}
        </div>
      )}
      <h2
        id={id}
        className="font-heading text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-[2.75rem] lg:leading-[1.1]"
      >
        {title}
      </h2>
      {description && (
        <p className="text-base leading-relaxed text-[#B5ADB0] sm:text-lg">
          {description}
        </p>
      )}
    </div>
  );
}
