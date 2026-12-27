import { NextResponse } from "next/server";
import {
  extractBackendErrorMessage,
  fetchAuthenticatedUser,
  getBackendApiUrl,
  setSessionCookie,
} from "@/lib/server/auth";

export async function POST(request: Request) {
  let payload: { email?: unknown; password?: unknown };
  try {
    payload = (await request.json()) as { email?: unknown; password?: unknown };
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  const email = typeof payload.email === "string" ? payload.email.trim() : "";
  const password = typeof payload.password === "string" ? payload.password : "";

  if (!email || !password) {
    return NextResponse.json(
      { error: "Email and password are required." },
      { status: 422 }
    );
  }

  try {
    const loginRes = await fetch(`${getBackendApiUrl()}/api/auth/login`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ email, password }),
      cache: "no-store",
    });

    const loginBody = (await loginRes.json().catch(() => null)) as {
      access_token?: unknown;
      detail?: unknown;
    } | null;

    if (!loginRes.ok) {
      return NextResponse.json(
        {
          error: extractBackendErrorMessage(
            loginBody,
            loginRes.status === 401
              ? "Invalid email or password."
              : "Unable to sign in. Please try again."
          ),
        },
        { status: loginRes.status }
      );
    }

    const token =
      loginBody && typeof loginBody.access_token === "string"
        ? loginBody.access_token.trim()
        : "";
    if (!token) {
      return NextResponse.json(
        { error: "Unexpected response from authentication server." },
        { status: 502 }
      );
    }

    const me = await fetchAuthenticatedUser(token);
    if (!me.user) {
      return NextResponse.json(
        { error: "Could not load your account details after signing in." },
        { status: me.status === 401 ? 401 : 502 }
      );
    }

    const response = NextResponse.json({ user: me.user }, { status: 200 });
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
