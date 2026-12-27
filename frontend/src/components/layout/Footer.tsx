import Link from "next/link";
import { Sparkles } from "lucide-react";

const NAV_LINKS = [
  { href: "/#home", label: "Home" },
  { href: "/restaurants", label: "Explore" },
  { href: "/#cuisines", label: "Cuisines" },
  { href: "/#how-it-works", label: "How It Works" },
] as const;

const PRODUCT_LINKS = [
  { href: "/#why-twiggy", label: "Intelligent Discovery" },
  { href: "/#why-twiggy", label: "Personalised Choices" },
  { href: "/#how-it-works", label: "Review & Order" },
  { href: "/chat", label: "AI Workspace" },
] as const;

export function Footer() {
  return (
    <footer className="border-t border-white/[0.08] bg-[#0B0A0A]">
      <div className="mx-auto max-w-6xl px-5 py-14 sm:px-6 lg:py-16">
        <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-4">
            <Link href="#home" className="inline-flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18]">
                <Sparkles className="h-4 w-4 text-white" aria-hidden="true" />
              </span>
              <span className="font-heading text-lg font-bold tracking-tight text-white">
                Twiggy <span className="text-[#FF8A3D]">Genie</span>
              </span>
            </Link>
            <p className="max-w-xs text-sm leading-relaxed text-[#81787B]">
              An AI-powered food ordering assistant combining natural
              conversation with transparent order review and explicit
              confirmation.
            </p>
          </div>

          <div>
            <h3 className="font-heading text-sm font-semibold tracking-wider text-white uppercase">
              Navigation
            </h3>
            <ul className="mt-4 space-y-2.5 text-sm">
              {NAV_LINKS.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    className="text-[#B5ADB0] transition-colors hover:text-[#FF8A3D]"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-heading text-sm font-semibold tracking-wider text-white uppercase">
              Product
            </h3>
            <ul className="mt-4 space-y-2.5 text-sm">
              {PRODUCT_LINKS.map((link) => (
                <li key={link.label}>
                  <Link
                    href={link.href}
                    className="text-[#B5ADB0] transition-colors hover:text-[#FF8A3D]"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-heading text-sm font-semibold tracking-wider text-white uppercase">
              Contact
            </h3>
            <p className="mt-4 text-sm leading-relaxed text-[#81787B]">
              Contact details placeholder — to be configured prior to public
              deployment.
            </p>
          </div>
        </div>

        <div className="mt-12 flex flex-col gap-3 border-t border-white/[0.06] pt-6 text-xs text-[#81787B] sm:flex-row sm:items-center sm:justify-between">
          <p>© 2026 Twiggy Genie. All rights reserved.</p>
          <p>
            Trending landing cards show sample preview data; discovery &amp; ordering use the live backend.
          </p>
        </div>
      </div>
    </footer>
  );
}
