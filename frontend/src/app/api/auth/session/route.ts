import { NextResponse } from "next/server";
import {
  clearSessionCookie,
  fetchAuthenticatedUser,
  getSessionToken,
} from "@/lib/server/auth";

export async function GET() {
  const token = await getSessionToken();
  if (!token) {
    return NextResponse.json({ user: null }, { status: 200 });
  }

  try {
    const me = await fetchAuthenticatedUser(token);
    if (me.user) {
      return NextResponse.json({ user: me.user }, { status: 200 });
    }

    if (me.status === 401 || me.status === 403) {
      const response = NextResponse.json(
        { user: null, error: "Your session has expired. Please sign in again." },
        { status: 401 }
      );
      clearSessionCookie(response);
      return response;
    }

    return NextResponse.json(
      { user: null, error: "Unable to verify your session right now." },
      { status: 502 }
    );
  } catch {
    return NextResponse.json(
      {
        user: null,
        error:
          "Unable to reach the authentication server. Please verify the backend is running.",
      },
      { status: 503 }
    );
  }
}
