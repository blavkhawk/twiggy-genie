import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function GET(
  _request: Request,
  context: { params: Promise<{ orderId: string }> }
) {
  const { orderId } = await context.params;
  return proxyBackendAuthRequest(
    "GET",
    `/api/orders/${encodeURIComponent(orderId.trim())}/track`,
    "Could not load order tracking details."
  );
}
