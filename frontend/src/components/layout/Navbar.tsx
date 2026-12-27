"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Menu, Sparkles, UserRound, X } from "lucide-react";
import { LogoutButton } from "@/components/auth/LogoutButton";
import { useAuth } from "@/components/providers/AuthProvider";
import { Button } from "@/components/ui/Button";

const NAV_LINKS = [
  { href: "/#home", label: "Home" },
  { href: "/restaurants", label: "Explore" },
  { href: "/#how-it-works", label: "How It Works" },
  { href: "/#why-twiggy", label: "About" },
] as const;

export function Navbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { user, isLoading } = useAuth();

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [menuOpen]);

  return (
    <header className="fixed inset-x-0 top-0 z-50 px-3 pt-3 sm:px-6 sm:pt-4">
      <div className="glass-surface mx-auto flex max-w-6xl items-center justify-between gap-4 rounded-full px-4 py-2.5 shadow-[0_18px_45px_-20px_rgba(0,0,0,0.85)] sm:px-5">
        <Link
          href="/"
          className="inline-flex shrink-0 items-center gap-2.5 whitespace-nowrap"
          onClick={() => setMenuOpen(false)}
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_20px_rgba(255,107,36,0.45)]">
            <Sparkles className="h-4 w-4 text-white" aria-hidden="true" />
          </span>
          <span className="font-heading text-lg font-bold tracking-tight text-white">
            Twiggy <span className="text-[#FF8A3D]">Genie</span>
          </span>
        </Link>

        <nav
          aria-label="Primary"
          className="hidden items-center gap-1 md:flex"
        >
          <ul className="flex items-center gap-1">
            {NAV_LINKS.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className="inline-flex min-h-9 items-center rounded-full px-3.5 py-1.5 text-sm font-medium whitespace-nowrap text-[#B5ADB0] transition-colors duration-200 hover:bg-white/[0.05] hover:text-[#FF8A3D]"
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="hidden shrink-0 items-center gap-2 md:flex">
          {!isLoading && user ? (
            <>
              <Button href="/chat" variant="primary" size="sm">
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                Chat
              </Button>
              <Button href="/account" variant="secondary" size="sm">
                <UserRound className="h-4 w-4 text-[#FF8A3D]" aria-hidden="true" />
                Account
              </Button>
              <LogoutButton variant="ghost" size="sm" />
            </>
          ) : (
            <>
              <Button href="/login" variant="ghost" size="sm">
                Login
              </Button>
              <Button href="/register" variant="primary" size="sm">
                Get Started
              </Button>
            </>
          )}
        </div>

        <button
          type="button"
          aria-expanded={menuOpen}
          aria-controls="mobile-nav-panel"
          aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
          onClick={() => setMenuOpen((prev) => !prev)}
          className="inline-flex min-h-10 min-w-10 items-center justify-center rounded-full border border-white/12 bg-white/[0.04] text-white transition hover:border-[#FF6B24]/50 hover:text-[#FF8A3D] md:hidden"
        >
          {menuOpen ? (
            <X className="h-5 w-5" aria-hidden="true" />
          ) : (
            <Menu className="h-5 w-5" aria-hidden="true" />
          )}
        </button>
      </div>

      {menuOpen && (
        <nav
          id="mobile-nav-panel"
          aria-label="Mobile"
          className="glass-surface mx-auto mt-2 max-w-6xl rounded-3xl p-4 shadow-2xl md:hidden"
        >
          <ul className="flex flex-col gap-1">
            {NAV_LINKS.map((item) => (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="flex min-h-11 items-center rounded-2xl px-4 text-sm font-medium text-[#B5ADB0] transition-colors hover:bg-white/[0.06] hover:text-[#FF8A3D]"
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-col gap-2 border-t border-white/[0.08] pt-3 sm:flex-row">
            {!isLoading && user ? (
              <>
                <Button
                  href="/chat"
                  variant="primary"
                  size="md"
                  className="w-full"
                  onClick={() => setMenuOpen(false)}
                >
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  Chat with Genie
                </Button>
                <Button
                  href="/account"
                  variant="secondary"
                  size="md"
                  className="w-full"
                  onClick={() => setMenuOpen(false)}
                >
                  <UserRound className="h-4 w-4 text-[#FF8A3D]" aria-hidden="true" />
                  Account
                </Button>
                <LogoutButton variant="ghost" size="md" className="w-full" />
              </>
            ) : (
              <>
                <Button
                  href="/login"
                  variant="secondary"
                  size="md"
                  className="w-full"
                  onClick={() => setMenuOpen(false)}
                >
                  Login
                </Button>
                <Button
                  href="/register"
                  variant="primary"
                  size="md"
                  className="w-full"
                  onClick={() => setMenuOpen(false)}
                >
                  Get Started
                </Button>
              </>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
