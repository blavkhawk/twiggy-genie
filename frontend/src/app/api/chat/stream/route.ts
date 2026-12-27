import { NextResponse } from "next/server";
import {
  clearSessionCookie,
  extractBackendErrorMessage,
  getBackendApiUrl,
  getSessionToken,
} from "@/lib/server/auth";

export async function POST(request: Request) {
  const token = await getSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: "Please sign in to chat with Genie.", code: "unauthorized" },
      { status: 401 }
    );
  }

  let body: { conversation_id?: unknown; message?: unknown };
  try {
    body = (await request.json()) as {
      conversation_id?: unknown;
      message?: unknown;
    };
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  const message = typeof body.message === "string" ? body.message.trim() : "";
  const conversationId =
    typeof body.conversation_id === "string" && body.conversation_id.trim()
      ? body.conversation_id.trim()
      : null;

  if (!message) {
    return NextResponse.json(
      { error: "Message must not be empty." },
      { status: 422 }
    );
  }

  try {
    const upstream = await fetch(`${getBackendApiUrl()}/api/chat/stream`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify({
        conversation_id: conversationId,
        message,
      }),
      cache: "no-store",
      signal: request.signal,
    });

    if (!upstream.ok || !upstream.body) {
      const errBody = await upstream.json().catch(() => null);
      const response = NextResponse.json(
        {
          error: extractBackendErrorMessage(
            errBody,
            upstream.status === 401
              ? "Your session has expired. Please sign in again."
              : "Could not start streaming chat."
          ),
        },
        { status: upstream.ok ? 502 : upstream.status }
      );
      if (upstream.status === 401) {
        clearSessionCookie(response);
      }
      return response;
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    if (request.signal.aborted) {
      return new Response(null, { status: 499 });
    }
    return NextResponse.json(
      { error: "Unable to reach the AI chat service. Please try again." },
      { status: 503 }
    );
  }
}
