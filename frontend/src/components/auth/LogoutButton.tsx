"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2, LogOut } from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { Button } from "@/components/ui/Button";

interface LogoutButtonProps {
  variant?: "secondary" | "ghost";
  size?: "sm" | "md";
  className?: string;
}

export function LogoutButton({
  variant = "secondary",
  size = "sm",
  className,
}: LogoutButtonProps) {
  const router = useRouter();
  const { logout } = useAuth();
  const [pending, setPending] = useState(false);

  const handleLogout = async () => {
    setPending(true);
    try {
      await logout();
      router.replace("/");
      router.refresh();
    } finally {
      setPending(false);
    }
  };

  return (
    <Button
      type="button"
      variant={variant}
      size={size}
      disabled={pending}
      onClick={handleLogout}
      className={className}
    >
      {pending ? (
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      ) : (
        <LogOut className="h-4 w-4" aria-hidden="true" />
      )}
      Sign Out
    </Button>
  );
}
