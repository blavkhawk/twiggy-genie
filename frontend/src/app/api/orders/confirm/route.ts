import { NextResponse } from "next/server";
import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function POST(request: Request) {
  let body: { confirmation_id?: unknown; additional_confirmation?: unknown };
  try {
    body = (await request.json()) as {
      confirmation_id?: unknown;
      additional_confirmation?: unknown;
    };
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
    "/api/orders/confirm",
    "Could not confirm order preview.",
    {
      confirmation_id: confirmationId,
      additional_confirmation: Boolean(body.additional_confirmation),
    }
  );
}
