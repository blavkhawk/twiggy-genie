"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AlertCircle, Loader2 } from "lucide-react";
import { PasswordInput } from "@/components/auth/PasswordInput";
import { useAuth } from "@/components/providers/AuthProvider";
import { Button } from "@/components/ui/Button";
import {
  COMMON_ALLERGEN_OPTIONS,
  COMMON_CITY_OPTIONS,
  SUPPORTED_DIET_OPTIONS,
  type SupportedDiet,
} from "@/types/auth";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface FieldErrors {
  email?: string;
  password?: string;
  confirmPassword?: string;
  city?: string;
  defaultBudget?: string;
}

export function RegisterForm() {
  const router = useRouter();
  const { register } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState<SupportedDiet>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState("500");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});

  const toggleAllergen = (item: string) => {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const errors: FieldErrors = {};
    const trimmedEmail = email.trim();
    const trimmedCity = city.trim();
    const parsedBudget = Number(defaultBudget);

    if (!trimmedEmail) {
      errors.email = "Email address is required.";
    } else if (!EMAIL_RE.test(trimmedEmail)) {
      errors.email = "Please enter a valid email address.";
    }
    if (!password) {
      errors.password = "Password is required.";
    } else if (password.length < 8) {
      errors.password = "Password must be at least 8 characters.";
    } else if (password.length > 128) {
      errors.password = "Password must be 128 characters or fewer.";
    }
    if (confirmPassword !== password) {
      errors.confirmPassword = "Passwords do not match.";
    }
    if (!trimmedCity) {
      errors.city = "City is required.";
    }
    if (Number.isNaN(parsedBudget) || parsedBudget < 0) {
      errors.defaultBudget = "Default budget must be 0 or greater.";
    }

    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    setSubmitting(true);
    try {
      const result = await register({
        email: trimmedEmail,
        password,
        city: trimmedCity,
        diet,
        allergens,
        default_budget: parsedBudget,
      });

      if (!result.ok) {
        setFormError(result.error || "Could not create your account.");
        return;
      }

      if (result.redirectToLogin) {
        router.replace("/login?registered=1");
        return;
      }

      router.replace("/chat");
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="mb-6">
        <h1 className="font-heading text-3xl font-bold tracking-tight text-white">
          Create account
        </h1>
        <p className="mt-2 text-sm text-[#B5ADB0]">
          Set up your dining profile so Genie respects your preferences from the
          first message.
        </p>
      </div>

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
            htmlFor="register-email"
            className="block text-sm font-medium text-[#E6E0E2]"
          >
            Email address
          </label>
          <input
            id="register-email"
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
            aria-describedby={fieldErrors.email ? "register-email-error" : undefined}
            className={`min-h-11 w-full rounded-xl border bg-[#0E0D0D]/90 px-4 text-sm text-white placeholder:text-[#81787B] transition focus:border-[#FF6B24] focus:outline-none ${
              fieldErrors.email
                ? "border-red-500/70"
                : "border-white/12 hover:border-white/25"
            }`}
          />
          {fieldErrors.email && (
            <p
              id="register-email-error"
              role="alert"
              className="text-xs font-medium text-red-400"
            >
              {fieldErrors.email}
            </p>
          )}
        </div>

        <PasswordInput
          id="register-password"
          name="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          enterKeyHint="next"
          placeholder="Minimum 8 characters"
          hint="Must be between 8 and 128 characters."
          minLength={8}
          error={fieldErrors.password}
        />

        <PasswordInput
          id="register-confirm-password"
          name="confirmPassword"
          label="Confirm password"
          value={confirmPassword}
          onChange={setConfirmPassword}
          autoComplete="new-password"
          enterKeyHint="next"
          placeholder="Re-enter your password"
          minLength={8}
          error={fieldErrors.confirmPassword}
        />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <label
              htmlFor="register-city"
              className="block text-sm font-medium text-[#E6E0E2]"
            >
              City
            </label>
            <input
              id="register-city"
              name="city"
              type="text"
              list="twiggy-city-options"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              autoComplete="address-level2"
              placeholder="Bengaluru"
              required
              aria-invalid={fieldErrors.city ? "true" : undefined}
              aria-describedby={fieldErrors.city ? "register-city-error" : undefined}
              className={`min-h-11 w-full rounded-xl border bg-[#0E0D0D]/90 px-4 text-sm text-white placeholder:text-[#81787B] transition focus:border-[#FF6B24] focus:outline-none ${
                fieldErrors.city
                  ? "border-red-500/70"
                  : "border-white/12 hover:border-white/25"
              }`}
            />
            <datalist id="twiggy-city-options">
              {COMMON_CITY_OPTIONS.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
            {fieldErrors.city && (
              <p
                id="register-city-error"
                role="alert"
                className="text-xs font-medium text-red-400"
              >
                {fieldErrors.city}
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="register-budget"
              className="block text-sm font-medium text-[#E6E0E2]"
            >
              Default budget (₹)
            </label>
            <input
              id="register-budget"
              name="default_budget"
              type="number"
              inputMode="decimal"
              min={0}
              step="10"
              value={defaultBudget}
              onChange={(e) => setDefaultBudget(e.target.value)}
              aria-invalid={fieldErrors.defaultBudget ? "true" : undefined}
              aria-describedby={
                fieldErrors.defaultBudget ? "register-budget-error" : undefined
              }
              className={`min-h-11 w-full rounded-xl border bg-[#0E0D0D]/90 px-4 text-sm text-white placeholder:text-[#81787B] transition focus:border-[#FF6B24] focus:outline-none ${
                fieldErrors.defaultBudget
                  ? "border-red-500/70"
                  : "border-white/12 hover:border-white/25"
              }`}
            />
            {fieldErrors.defaultBudget && (
              <p
                id="register-budget-error"
                role="alert"
                className="text-xs font-medium text-red-400"
              >
                {fieldErrors.defaultBudget}
              </p>
            )}
          </div>
        </div>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-[#E6E0E2]">
            Dietary preference
          </legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {SUPPORTED_DIET_OPTIONS.map((option) => {
              const selected = diet === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => setDiet(option.value)}
                  className={`min-h-9 rounded-xl border px-2.5 text-xs font-semibold transition ${
                    selected
                      ? "border-[#FF6B24]/70 bg-[#FF6B24]/18 text-[#FF8A3D]"
                      : "border-white/10 bg-white/[0.03] text-[#B5ADB0] hover:border-white/25 hover:text-white"
                  }`}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </fieldset>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-[#E6E0E2]">
            Listed allergens to avoid{" "}
            <span className="font-normal text-[#81787B]">(optional)</span>
          </legend>
          <div className="flex flex-wrap gap-1.5">
            {COMMON_ALLERGEN_OPTIONS.map((item) => {
              const active = allergens.includes(item);
              return (
                <button
                  key={item}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleAllergen(item)}
                  className={`min-h-8 rounded-full border px-3 text-xs font-medium capitalize transition ${
                    active
                      ? "border-[#D6A45B]/70 bg-[#D6A45B]/15 text-[#D6A45B]"
                      : "border-white/10 bg-white/[0.03] text-[#B5ADB0] hover:border-white/25 hover:text-white"
                  }`}
                >
                  {item.replace("_", " ")}
                </button>
              );
            })}
          </div>
        </fieldset>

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
              Creating Account...
            </>
          ) : (
            "Create Account"
          )}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-[#B5ADB0]">
        Already have an account?{" "}
        <Link
          href="/login"
          className="font-semibold text-[#FF8A3D] underline-offset-4 transition hover:underline"
        >
          Sign in
        </Link>
      </p>
    </div>
  );
}
