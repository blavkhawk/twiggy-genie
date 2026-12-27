import { NextResponse } from "next/server";
import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function POST(request: Request) {
  let body: { confirmation_id?: unknown };
  try {
    body = (await request.json()) as { confirmation_id?: unknown };
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  const confirmationId =
    typeof body.confirmation_id === "string" ? body.confirmation_id.trim() : "";
  if (!confirmationId) {
    return NextResponse.json(
      { error: "confirmation_id is required." },
      { status: 422 }
    );
  }

  return proxyBackendAuthRequest(
    "POST",
    "/api/orders/place",
    "Could not place order.",
    { confirmation_id: confirmationId }
  );
}
