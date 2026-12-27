"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { AuthUser, LoginPayload, RegisterPayload } from "@/types/auth";

interface AuthActionResult {
  ok: boolean;
  error?: string;
  redirectToLogin?: boolean;
}

interface AuthContextValue {
  user: AuthUser | null;
  isLoading: boolean;
  error: string | null;
  clearError: () => void;
  refreshSession: () => Promise<AuthUser | null>;
  login: (payload: LoginPayload) => Promise<AuthActionResult>;
  register: (payload: RegisterPayload) => Promise<AuthActionResult>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const didFetchRef = useRef(false);

  const clearError = useCallback(() => setError(null), []);

  const refreshSession = useCallback(async (): Promise<AuthUser | null> => {
    setIsLoading(true);
    try {
      const res = await fetch("/api/auth/session", {
        method: "GET",
        cache: "no-store",
        credentials: "same-origin",
      });
      const data = (await res.json().catch(() => null)) as {
        user?: AuthUser | null;
        error?: string;
      } | null;

      if (res.ok && data?.user) {
        setUser(data.user);
        setError(null);
        return data.user;
      }

      setUser(null);
      if (res.status === 401 && data?.error) {
        setError(data.error);
      } else if (!res.ok && data?.error) {
        setError(data.error);
      }
      return null;
    } catch {
      setUser(null);
      setError("Unable to reach the authentication server.");
      return null;
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (didFetchRef.current) return;
    didFetchRef.current = true;
    void refreshSession();
  }, [refreshSession]);

  const login = useCallback(
    async (payload: LoginPayload): Promise<AuthActionResult> => {
      setError(null);
      try {
        const res = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify(payload),
        });
        const data = (await res.json().catch(() => null)) as {
          user?: AuthUser;
          error?: string;
        } | null;

        if (!res.ok || !data?.user) {
          const message =
            data?.error || "Invalid email or password. Please try again.";
          setError(message);
          return { ok: false, error: message };
        }

        setUser(data.user);
        return { ok: true };
      } catch {
        const message =
          "Network error while signing in. Please verify your connection and try again.";
        setError(message);
        return { ok: false, error: message };
      }
    },
    []
  );

  const register = useCallback(
    async (payload: RegisterPayload): Promise<AuthActionResult> => {
      setError(null);
      try {
        const res = await fetch("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify(payload),
        });
        const data = (await res.json().catch(() => null)) as {
          user?: AuthUser | null;
          redirectToLogin?: boolean;
          error?: string;
        } | null;

        if (!res.ok) {
          const message =
            data?.error || "Could not create your account. Please try again.";
          setError(message);
          return { ok: false, error: message };
        }

        if (data?.user) {
          setUser(data.user);
          return { ok: true };
        }

        return { ok: true, redirectToLogin: Boolean(data?.redirectToLogin) };
      } catch {
        const message =
          "Network error while creating your account. Please try again.";
        setError(message);
        return { ok: false, error: message };
      }
    },
    []
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
      });
    } finally {
      setUser(null);
      setError(null);
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      error,
      clearError,
      refreshSession,
      login,
      register,
      logout,
    }),
    [user, isLoading, error, clearError, refreshSession, login, register, logout]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return ctx;
}
