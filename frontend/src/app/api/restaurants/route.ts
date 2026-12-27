import type { NextRequest } from "next/server";
import { proxyBackendGet } from "@/lib/server/backend";

const ALLOWED_PARAMS = [
  "city",
  "cuisine",
  "veg_only",
  "min_rating",
  "max_price_band",
  "sort_by",
  "limit",
  "offset",
] as const;

export async function GET(request: NextRequest) {
  const params = new URLSearchParams();
  for (const key of ALLOWED_PARAMS) {
    const value = request.nextUrl.searchParams.get(key);
    if (value !== null && value.trim() !== "") {
      params.set(key, value.trim());
    }
  }
  const qs = params.toString();
  return proxyBackendGet(
    `/api/restaurants${qs ? `?${qs}` : ""}`,
    "Could not load restaurants."
  );
}
