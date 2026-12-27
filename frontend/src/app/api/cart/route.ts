import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function GET() {
  return proxyBackendAuthRequest("GET", "/api/cart", "Could not load your cart.");
}

export async function DELETE() {
  return proxyBackendAuthRequest(
    "DELETE",
    "/api/cart",
    "Could not clear your cart."
  );
}
