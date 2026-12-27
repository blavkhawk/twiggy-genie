import { NextResponse } from "next/server";
import {
  clearSessionCookie,
  extractBackendErrorMessage,
  getBackendApiUrl,
  getSessionToken,
} from "@/lib/server/auth";

/**
 * Forward a GET request to the FastAPI Commerce API, attaching the user's
 * HttpOnly `tg_session` cookie as a Bearer JWT when present.
 * Never exposes raw tokens to client JavaScript.
 */
export async function proxyBackendGet(
  backendPathWithQuery: string,
  fallbackError: string
): Promise<NextResponse> {
  const token = await getSessionToken();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    const res = await fetch(`${getBackendApiUrl()}${backendPathWithQuery}`, {
      method: "GET",
      headers,
      cache: "no-store",
    });

    const body = await res.json().catch(() => null);

    if (!res.ok) {
      const response = NextResponse.json(
        { error: extractBackendErrorMessage(body, fallbackError) },
        { status: res.status }
      );
      if (res.status === 401 && token) {
        clearSessionCookie(response);
      }
      return response;
    }

    return NextResponse.json(body, { status: 200 });
  } catch {
    return NextResponse.json(
      { error: "Unable to reach the backend service. Please try again." },
      { status: 503 }
    );
  }
}

function extractStructuredError(
  body: unknown,
  fallback: string
): { error: string; code?: string } {
  if (body && typeof body === "object") {
    const detail = (body as { detail?: unknown }).detail;
    if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      const d = detail as { message?: unknown; code?: unknown };
      const message =
        typeof d.message === "string" && d.message.trim()
          ? d.message.trim()
          : fallback;
      const code = typeof d.code === "string" ? d.code : undefined;
      return { error: message, code };
    }
  }
  return { error: extractBackendErrorMessage(body, fallback) };
}

/**
 * Forward an authenticated request (`GET`, `POST`, `PATCH`, `DELETE`) to the
 * FastAPI backend using the HttpOnly `tg_session` cookie. Never exposes raw JWTs.
 */
export async function proxyBackendAuthRequest(
  method: "GET" | "POST" | "PATCH" | "DELETE",
  backendPath: string,
  fallbackError: string,
  jsonBody?: unknown
): Promise<NextResponse> {
  const token = await getSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: "Please sign in to continue.", code: "unauthorized" },
      { status: 401 }
    );
  }

  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    Accept: "application/json",
  };
  if (jsonBody !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  try {
    const res = await fetch(`${getBackendApiUrl()}${backendPath}`, {
      method,
      headers,
      body: jsonBody !== undefined ? JSON.stringify(jsonBody) : undefined,
      cache: "no-store",
    });

    const body = await res.json().catch(() => null);

    if (!res.ok) {
      const err = extractStructuredError(body, fallbackError);
      const response = NextResponse.json(err, { status: res.status });
      if (res.status === 401) {
        clearSessionCookie(response);
      }
      return response;
    }

    return NextResponse.json(body, { status: res.status });
  } catch {
    return NextResponse.json(
      { error: "Unable to reach the backend service. Please try again." },
      { status: 503 }
    );
  }
}
