import type { NextRequest } from "next/server";
import { proxyBackendGet } from "@/lib/server/backend";

const ALLOWED_PARAMS = [
  "search",
  "veg_type",
  "jain_only",
  "max_price",
  "sort_by",
  "limit",
  "offset",
] as const;

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ restaurantId: string }> }
) {
  const { restaurantId } = await context.params;
  const safeId = encodeURIComponent(restaurantId.trim());
  const params = new URLSearchParams();
  for (const key of ALLOWED_PARAMS) {
    const value = request.nextUrl.searchParams.get(key);
    if (value !== null && value.trim() !== "") {
      params.set(key, value.trim());
    }
  }
  const qs = params.toString();
  return proxyBackendGet(
    `/api/restaurants/${safeId}/menu${qs ? `?${qs}` : ""}`,
    "Could not load restaurant menu."
  );
}
