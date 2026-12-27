import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Genie Workspace | Twiggy Genie",
  description: "Your AI-powered food ordering workspace.",
};

export default function ChatLayout({ children }: { children: ReactNode }) {
  return children;
}
