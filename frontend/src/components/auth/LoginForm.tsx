"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { PasswordInput } from "@/components/auth/PasswordInput";
import { useAuth } from "@/components/providers/AuthProvider";
import { Button } from "@/components/ui/Button";

interface LoginFormProps {
  nextPath?: string;
  registeredNotice?: boolean;
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginForm({
  nextPath = "/chat",
  registeredNotice = false,
}: LoginFormProps) {
  const router = useRouter();
  const { login } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string;
    password?: string;
  }>({});

  const safeNext =
    nextPath.startsWith("/") && !nextPath.startsWith("//")
      ? nextPath
      : "/chat";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const nextFieldErrors: { email?: string; password?: string } = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      nextFieldErrors.email = "Email address is required.";
    } else if (!EMAIL_RE.test(trimmedEmail)) {
      nextFieldErrors.email = "Please enter a valid email address.";
    }
    if (!password) {
      nextFieldErrors.password = "Password is required.";
    }

    setFieldErrors(nextFieldErrors);
    if (Object.keys(nextFieldErrors).length > 0) return;

    setSubmitting(true);
    try {
      const result = await login({ email: trimmedEmail, password });
      if (!result.ok) {
        setFormError(result.error || "Invalid email or password.");
        return;
      }
      router.replace(safeNext);
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="mb-6">
        <h1 className="font-heading text-3xl font-bold tracking-tight text-white">
          Welcome back
        </h1>
        <p className="mt-2 text-sm text-[#B5ADB0]">
          Sign in with your Twiggy Genie account to continue.
        </p>
      </div>

      {registeredNotice && !formError && (
        <div
          role="status"
          className="mb-5 flex items-start gap-2.5 rounded-2xl border border-[#39B878]/40 bg-[#39B878]/10 p-3.5 text-sm text-[#B9F2D4]"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#39B878]" aria-hidden="true" />
          <p>Your account was created. Please sign in to continue.</p>
        </div>
      )}

      {formError && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-2.5 rounded-2xl border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" aria-hidden="true" />
          <p>{formError}</p>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div className="space-y-1.5">
          <label
            htmlFor="login-email"
            className="block text-sm font-medium text-[#E6E0E2]"
          >
            Email address
          </label>
          <input
            id="login-email"
            name="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            spellCheck={false}
            enterKeyHint="next"
            placeholder="you@example.com"
            required
            aria-invalid={fieldErrors.email ? "true" : undefined}
            aria-describedby={fieldErrors.email ? "login-email-error" : undefined}
            className={`min-h-11 w-full rounded-xl border bg-[#0E0D0D]/90 px-4 text-sm text-white placeholder:text-[#81787B] transition focus:border-[#FF6B24] focus:outline-none ${
              fieldErrors.email
                ? "border-red-500/70"
                : "border-white/12 hover:border-white/25"
            }`}
          />
          {fieldErrors.email && (
            <p
              id="login-email-error"
              role="alert"
              className="text-xs font-medium text-red-400"
            >
              {fieldErrors.email}
            </p>
          )}
        </div>

        <PasswordInput
          id="login-password"
          name="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          enterKeyHint="done"
          placeholder="Enter your password"
          error={fieldErrors.password}
        />

        <Button
          type="submit"
          variant="primary"
          size="lg"
          disabled={submitting}
          className="mt-2 w-full"
        >
          {submitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Signing In...
            </>
          ) : (
            "Sign In"
          )}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-[#B5ADB0]">
        New to Twiggy Genie?{" "}
        <Link
          href="/register"
          className="font-semibold text-[#FF8A3D] underline-offset-4 transition hover:underline"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
