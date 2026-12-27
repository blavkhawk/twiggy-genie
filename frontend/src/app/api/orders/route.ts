import { NextRequest } from "next/server";
import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;
  const params = new URLSearchParams();
  const limit = searchParams.get("limit");
  const offset = searchParams.get("offset");
  if (limit) params.set("limit", limit);
  if (offset) params.set("offset", offset);
  const qs = params.toString();

  return proxyBackendAuthRequest(
    "GET",
    qs ? `/api/orders?${qs}` : "/api/orders",
    "Could not load your order history."
  );
}
