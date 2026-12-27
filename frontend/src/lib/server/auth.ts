import { cookies } from "next/headers";
import type { NextResponse } from "next/server";
import type { AuthUser } from "@/types/auth";

export const SESSION_COOKIE_NAME = "tg_session";
const DEFAULT_MAX_AGE_SECONDS = 60 * 60; // Matches backend default 60 minutes.

export function getBackendApiUrl(): string {
  const raw =
    process.env.BACKEND_API_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000";
  return raw.replace(/\/+$/, "");
}

/**
 * Read only the numeric `exp` claim to align cookie lifetime with backend JWT expiry.
 * Never trusts payload claims for authorization — the FastAPI backend verifies
 * signature, algorithm, expiry, and active DB user status on every request.
 */
function extractJwtMaxAgeSeconds(token: string): number {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return DEFAULT_MAX_AGE_SECONDS;
    const decoded = JSON.parse(
      Buffer.from(parts[1], "base64url").toString("utf-8")
    ) as { exp?: unknown };
    if (typeof decoded.exp !== "number") return DEFAULT_MAX_AGE_SECONDS;
    const remaining = Math.floor(decoded.exp - Date.now() / 1000);
    return remaining > 0 ? remaining : 0;
  } catch {
    return DEFAULT_MAX_AGE_SECONDS;
  }
}

export function setSessionCookie(response: NextResponse, token: string): void {
  const maxAge = extractJwtMaxAgeSeconds(token);
  response.cookies.set(SESSION_COOKIE_NAME, token, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: process.env.NODE_ENV === "production",
    maxAge,
  });
}

export function clearSessionCookie(response: NextResponse): void {
  response.cookies.set(SESSION_COOKIE_NAME, "", {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: process.env.NODE_ENV === "production",
    maxAge: 0,
  });
}

export async function getSessionToken(): Promise<string | null> {
  const cookieStore = await cookies();
  const value = cookieStore.get(SESSION_COOKIE_NAME)?.value?.trim();
  return value || null;
}

export function extractBackendErrorMessage(
  body: unknown,
  fallback: string
): string {
  if (!body || typeof body !== "object") return fallback;
  const detail = (body as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first && typeof first === "object" && "msg" in first) {
      const msg = String((first as { msg: unknown }).msg || "").trim();
      const loc = Array.isArray((first as { loc?: unknown }).loc)
        ? (first as { loc: unknown[] }).loc
            .filter((p) => p !== "body")
            .join(" ")
        : "";
      if (msg) {
        return loc ? `${loc}: ${msg}` : msg;
      }
    }
  }
  return fallback;
}

export async function fetchAuthenticatedUser(
  token: string
): Promise<{ status: number; user: AuthUser | null }> {
  const res = await fetch(`${getBackendApiUrl()}/api/auth/me`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
    cache: "no-store",
  });
  if (!res.ok) {
    return { status: res.status, user: null };
  }
  const user = (await res.json()) as AuthUser;
  return { status: 200, user };
}
