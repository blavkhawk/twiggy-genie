import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function POST() {
  return proxyBackendAuthRequest(
    "POST",
    "/api/orders/preview",
    "Could not generate order preview."
  );
}
