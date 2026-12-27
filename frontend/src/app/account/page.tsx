import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  MapPin,
  ShieldAlert,
  Sparkles,
  Wallet,
} from "lucide-react";
import { LogoutButton } from "@/components/auth/LogoutButton";
import { fetchAuthenticatedUser, getSessionToken } from "@/lib/server/auth";

export const metadata: Metadata = {
  title: "Account | Twiggy Genie",
  description: "Your authenticated Twiggy Genie dining profile.",
};

async function AuthenticatedAccountContent() {
  const token = await getSessionToken();
  if (!token) {
    redirect("/login?next=/account");
  }

  let result;
  try {
    result = await fetchAuthenticatedUser(token);
  } catch {
    return (
      <div className="glass-surface mx-auto max-w-xl rounded-3xl p-8 text-center">
        <ShieldAlert className="mx-auto h-8 w-8 text-[#D6A45B]" aria-hidden="true" />
        <h1 className="font-heading mt-4 text-2xl font-bold text-white">
          Backend temporarily unavailable
        </h1>
        <p className="mt-2 text-sm text-[#B5ADB0]">
          We could not verify your session with the authentication server right
          now. Please ensure the FastAPI backend is running and try again.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Link
            href="/"
            className="inline-flex min-h-10 items-center rounded-full border border-white/15 px-5 text-sm font-semibold text-white transition hover:border-[#FF6B24]/50"
          >
            Back to Home
          </Link>
        </div>
      </div>
    );
  }

  if (!result.user) {
    redirect("/login?next=/account");
  }

  const { user } = result;
  const profile = user.profile;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Link
          href="/"
          className="inline-flex min-h-10 items-center gap-2 rounded-full border border-white/12 bg-white/[0.03] px-4 text-sm font-medium text-[#B5ADB0] transition hover:border-[#FF6B24]/45 hover:text-[#FF8A3D]"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to Home
        </Link>
        <Link
          href="/chat"
          className="inline-flex min-h-10 items-center gap-2 rounded-full bg-gradient-to-r from-[#FF6B24] to-[#FF8A3D] px-4 text-sm font-semibold text-[#080808] transition hover:brightness-110"
        >
          <Sparkles className="h-4 w-4" aria-hidden="true" />
          Open Chat
        </Link>
        <LogoutButton />
      </div>

      <section className="glass-surface rounded-3xl p-6 shadow-2xl sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#FF6B24] via-[#FF8A3D] to-[#650F18] shadow-[0_0_24px_rgba(255,107,36,0.4)]">
              <Sparkles className="h-5 w-5 text-white" aria-hidden="true" />
            </span>
            <div>
              <p className="text-xs font-semibold tracking-[0.18em] text-[#D6A45B] uppercase">
                Signed In
              </p>
              <h1 className="font-heading text-2xl font-bold text-white sm:text-3xl">
                Your Twiggy Genie Account
              </h1>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#39B878]/35 bg-[#39B878]/10 px-3 py-1 text-xs font-semibold text-[#39B878]">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Session Verified
          </span>
        </div>

        <dl className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.08] bg-[#0D0C0C]/80 p-4">
            <dt className="text-xs font-medium tracking-wider text-[#81787B] uppercase">
              Email
            </dt>
            <dd className="mt-1.5 break-all text-sm font-medium text-white">
              {user.email}
            </dd>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-[#0D0C0C]/80 p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-medium tracking-wider text-[#81787B] uppercase">
              <MapPin className="h-3.5 w-3.5 text-[#FF8A3D]" aria-hidden="true" />
              City
            </dt>
            <dd className="mt-1.5 text-sm font-medium text-white">
              {profile?.city || "Not set"}
            </dd>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-[#0D0C0C]/80 p-4">
            <dt className="text-xs font-medium tracking-wider text-[#81787B] uppercase">
              Dietary preference
            </dt>
            <dd className="mt-1.5 text-sm font-medium capitalize text-[#FF8A3D]">
              {profile?.diet || "Not set"}
            </dd>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-[#0D0C0C]/80 p-4">
            <dt className="inline-flex items-center gap-1.5 text-xs font-medium tracking-wider text-[#81787B] uppercase">
              <Wallet className="h-3.5 w-3.5 text-[#D6A45B]" aria-hidden="true" />
              Default budget
            </dt>
            <dd className="mt-1.5 text-sm font-medium text-white">
              ₹{profile?.default_budget ?? "0.00"}
            </dd>
          </div>
        </dl>

        <div className="mt-4 rounded-2xl border border-white/[0.08] bg-[#0D0C0C]/80 p-4">
          <p className="text-xs font-medium tracking-wider text-[#81787B] uppercase">
            Listed allergens to avoid
          </p>
          {profile?.allergens && profile.allergens.length > 0 ? (
            <div className="mt-2 flex flex-wrap gap-2">
              {profile.allergens.map((a) => (
                <span
                  key={a}
                  className="rounded-full border border-[#D6A45B]/40 bg-[#D6A45B]/12 px-3 py-1 text-xs font-medium capitalize text-[#D6A45B]"
                >
                  {a.replace("_", " ")}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-1.5 text-sm text-[#B5ADB0]">
              None listed. Note that empty allergen metadata on dishes is not
              medically verified allergen-free.
            </p>
          )}
        </div>
      </section>
    </div>
  );
}

export default function AccountPage() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-[#080808] px-5 py-14 text-white sm:px-6 sm:py-20">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,rgba(101,15,24,0.38),transparent_60%),radial-gradient(ellipse_at_bottom_right,rgba(255,107,36,0.1),transparent_55%)]"
      />
      <main id="main-content">
        <Suspense
          fallback={
            <div className="glass-surface mx-auto max-w-3xl rounded-3xl p-8 text-center text-sm text-[#B5ADB0]">
              Verifying your session...
            </div>
          }
        >
          <AuthenticatedAccountContent />
        </Suspense>
      </main>
    </div>
  );
}
