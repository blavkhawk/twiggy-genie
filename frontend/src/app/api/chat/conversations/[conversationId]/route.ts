import { proxyBackendAuthRequest } from "@/lib/server/backend";

export async function GET(
  _request: Request,
  context: { params: Promise<{ conversationId: string }> }
) {
  const { conversationId } = await context.params;
  return proxyBackendAuthRequest(
    "GET",
    `/api/chat/conversations/${encodeURIComponent(conversationId.trim())}`,
    "Could not load conversation."
  );
}
