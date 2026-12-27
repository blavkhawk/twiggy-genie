import { NextResponse } from "next/server";
import {
  extractBackendErrorMessage,
  fetchAuthenticatedUser,
  getBackendApiUrl,
  setSessionCookie,
} from "@/lib/server/auth";

export async function POST(request: Request) {
  let payload: Record<string, unknown>;
  try {
    payload = (await request.json()) as Record<string, unknown>;
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  const email = typeof payload.email === "string" ? payload.email.trim() : "";
  const password = typeof payload.password === "string" ? payload.password : "";
  const city = typeof payload.city === "string" ? payload.city.trim() : "";
  const diet = typeof payload.diet === "string" ? payload.diet.trim() : "veg";
  const allergens = Array.isArray(payload.allergens)
    ? payload.allergens.filter((a): a is string => typeof a === "string")
    : [];
  const defaultBudgetRaw =
    payload.default_budget !== undefined ? Number(payload.default_budget) : 500;

  if (!email || !password || !city) {
    return NextResponse.json(
      { error: "Email, password, and city are required." },
      { status: 422 }
    );
  }

  if (Number.isNaN(defaultBudgetRaw) || defaultBudgetRaw < 0) {
    return NextResponse.json(
      { error: "Default budget must be a non-negative number." },
      { status: 422 }
    );
  }

  try {
    const regRes = await fetch(`${getBackendApiUrl()}/api/auth/register`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({
        email,
        password,
        city,
        diet,
        allergens,
        default_budget: defaultBudgetRaw,
      }),
      cache: "no-store",
    });

    const regBody = (await regRes.json().catch(() => null)) as {
      access_token?: unknown;
      detail?: unknown;
    } | null;

    if (!regRes.ok) {
      return NextResponse.json(
        {
          error: extractBackendErrorMessage(
            regBody,
            regRes.status === 409
              ? "An account with this email already exists."
              : "Could not create your account. Please check your details."
          ),
        },
        { status: regRes.status }
      );
    }

    const token =
      regBody && typeof regBody.access_token === "string"
        ? regBody.access_token.trim()
        : "";
    if (!token) {
      // Honest fallback if a future backend omits token on signup.
      return NextResponse.json(
        { user: null, redirectToLogin: true },
        { status: 201 }
      );
    }

    const me = await fetchAuthenticatedUser(token);
    if (!me.user) {
      return NextResponse.json(
        { user: null, redirectToLogin: true },
        { status: 201 }
      );
    }

    const response = NextResponse.json({ user: me.user }, { status: 201 });
    setSessionCookie(response, token);
    return response;
  } catch {
    return NextResponse.json(
      {
        error:
          "Unable to reach the authentication server. Please verify the backend is running.",
      },
      { status: 503 }
    );
  }
}
