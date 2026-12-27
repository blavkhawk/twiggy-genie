import Link from "next/link";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost";
type Size = "sm" | "md" | "lg";

const VARIANT_CLASSES: Record<Variant, string> = {
  primary:
    "bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] text-[#080808] shadow-[0_8px_28px_-6px_rgba(255,107,36,0.55)] hover:shadow-[0_12px_34px_-4px_rgba(255,107,36,0.75)] hover:brightness-105 active:scale-[0.98] disabled:bg-none disabled:bg-[#1E1A1B] disabled:text-[#81787B] disabled:border disabled:border-white/10 disabled:shadow-none",
  secondary:
    "border border-white/15 bg-white/[0.04] text-white backdrop-blur-md hover:border-[#FF6B24]/50 hover:bg-white/[0.08] active:scale-[0.98] disabled:border-white/[0.08] disabled:bg-white/[0.02] disabled:text-[#81787B]",
  ghost:
    "text-[#B5ADB0] hover:text-[#FF8A3D] hover:bg-white/[0.04]",
};

const SIZE_CLASSES: Record<Size, string> = {
  sm: "min-h-10 px-4 py-2 text-sm",
  md: "min-h-11 px-6 py-2.5 text-sm",
  lg: "min-h-12 px-7 py-3 text-base",
};

const BASE_CLASSES =
  "inline-flex items-center justify-center gap-2 rounded-full font-semibold whitespace-nowrap transition-all duration-200 cursor-pointer disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-65 disabled:shadow-none disabled:hover:brightness-100 disabled:active:scale-100";

interface BaseProps {
  variant?: Variant;
  size?: Size;
  className?: string;
  children: ReactNode;
}

type ButtonProps = BaseProps &
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children" | "className"> & {
    href?: undefined;
  };

type LinkButtonProps = BaseProps &
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "children" | "className" | "href"> & {
    href: string;
  };

export function Button(props: ButtonProps | LinkButtonProps) {
  const { variant = "primary", size = "md", className = "", children } = props;
  const classes = `${BASE_CLASSES} ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`;

  if (typeof props.href === "string") {
    const {
      href,
      variant: _v,
      size: _s,
      className: _c,
      children: _ch,
      ...anchorProps
    } = props;
    void _v;
    void _s;
    void _c;
    void _ch;
    return (
      <Link href={href} className={classes} {...anchorProps}>
        {children}
      </Link>
    );
  }

  const {
    type = "button",
    variant: _v,
    size: _s,
    className: _c,
    children: _ch,
    ...buttonProps
  } = props;
  void _v;
  void _s;
  void _c;
  void _ch;
  return (
    <button type={type} className={classes} {...buttonProps}>
      {children}
    </button>
  );
}
