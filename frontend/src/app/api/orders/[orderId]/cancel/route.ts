import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function POST(
  _request: Request,
  context: { params: Promise<{ orderId: string }> }
) {
  const { orderId } = await context.params;
  return proxyBackendAuthRequest(
    "POST",
    `/api/orders/${encodeURIComponent(orderId.trim())}/cancel`,
    "Could not cancel this order."
  );
}
