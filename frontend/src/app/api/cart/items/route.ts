import { NextResponse } from "next/server";
import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function POST(request: Request) {
  let body: { dish_id?: unknown; quantity?: unknown };
  try {
    body = (await request.json()) as { dish_id?: unknown; quantity?: unknown };
  } catch {
    return NextResponse.json(
      { error: "Invalid request payload." },
      { status: 400 }
    );
  }

  const dishId = typeof body.dish_id === "string" ? body.dish_id.trim() : "";
  const quantity =
    typeof body.quantity === "number" && Number.isInteger(body.quantity)
      ? body.quantity
      : 1;

  if (!dishId) {
    return NextResponse.json(
      { error: "dish_id is required." },
      { status: 422 }
    );
  }

  return proxyBackendAuthRequest(
    "POST",
    "/api/cart/items",
    "Could not add dish to cart.",
    { dish_id: dishId, quantity }
  );
}
