import { proxyBackendGet } from "@/lib/server/backend";

export async function GET(
  _request: Request,
  context: { params: Promise<{ restaurantId: string }> }
) {
  const { restaurantId } = await context.params;
  const safeId = encodeURIComponent(restaurantId.trim());
  return proxyBackendGet(
    `/api/restaurants/${safeId}`,
    "Could not load restaurant details."
  );
}
