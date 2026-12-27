import { redirect } from "next/navigation";
import { Suspense } from "react";
import { WorkspaceLayout } from "@/components/workspace/WorkspaceLayout";
import { fetchAuthenticatedUser, getSessionToken } from "@/lib/server/auth";

async function ProtectedChatWorkspace() {
  const token = await getSessionToken();
  if (!token) {
    redirect("/login?next=/chat");
  }

  let verified = false;
  try {
    const result = await fetchAuthenticatedUser(token);
    verified = Boolean(result.user);
  } catch {
    // Allow shell render if backend is momentarily unreachable? Safer: redirect to login on unverified.
    redirect("/login?next=/chat");
  }

  if (!verified) {
    redirect("/login?next=/chat");
  }

  return <WorkspaceLayout />;
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-dvh items-center justify-center bg-[#080808] text-sm text-[#B5ADB0]">
          Loading Genie workspace...
        </div>
      }
    >
      <ProtectedChatWorkspace />
    </Suspense>
  );
}
