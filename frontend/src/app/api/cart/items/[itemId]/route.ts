import { NextResponse } from "next/server";
import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function PATCH(
  request: Request,
  context: { params: Promise<{ itemId: string }> }
) {
  const { itemId } = await context.params;
  let body: { quantity?: unknown };
  try {
    body = (await request.json()) as { quantity?: unknown };
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  if (typeof body.quantity !== "number" || !Number.isInteger(body.quantity)) {
    return NextResponse.json(
      { error: "quantity must be an integer." },
      { status: 422 }
    );
  }

  return proxyBackendAuthRequest(
    "PATCH",
    `/api/cart/items/${encodeURIComponent(itemId.trim())}`,
    "Could not update cart item quantity.",
    { quantity: body.quantity }
  );
}

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ itemId: string }> }
) {
  const { itemId } = await context.params;
  return proxyBackendAuthRequest(
    "DELETE",
    `/api/cart/items/${encodeURIComponent(itemId.trim())}`,
    "Could not remove item from cart."
  );
}
