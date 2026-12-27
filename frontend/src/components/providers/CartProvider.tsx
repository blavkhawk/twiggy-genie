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
import { useAuth } from "@/components/providers/AuthProvider";
import type {
  CartResponse,
  OrderConfirmResponse,
  OrderDetailResponse,
  OrderPreviewResponse,
} from "@/types/commerce";

export type OrderFlowStage =
  | "editing"
  | "preview"
  | "awaiting_additional"
  | "placed";

interface ActionResult {
  ok: boolean;
  error?: string;
  code?: string;
}

interface CartContextValue {
  cart: CartResponse | null;
  itemCount: number;
  loading: boolean;
  mutating: boolean;
  error: string | null;
  notice: string | null;
  preview: OrderPreviewResponse | null;
  confirmationInfo: OrderConfirmResponse | null;
  placedOrder: OrderDetailResponse | null;
  stage: OrderFlowStage;
  clearFeedback: () => void;
  refreshCart: () => Promise<void>;
  addItem: (dishId: string, quantity?: number) => Promise<ActionResult>;
  updateQuantity: (itemId: string, quantity: number) => Promise<ActionResult>;
  removeItem: (itemId: string) => Promise<ActionResult>;
  clearAllItems: () => Promise<ActionResult>;
  requestPreview: () => Promise<ActionResult>;
  cancelPreview: () => void;
  approveAndPlace: (additionalConfirmation?: boolean) => Promise<ActionResult>;
  dismissPlacedOrder: () => void;
}

const CartContext = createContext<CartContextValue | null>(null);

async function parseError(
  res: Response,
  fallback: string
): Promise<{ error: string; code?: string }> {
  const body = (await res.json().catch(() => null)) as {
    error?: unknown;
    code?: unknown;
  } | null;
  return {
    error:
      body && typeof body.error === "string" && body.error.trim()
        ? body.error
        : fallback,
    code: body && typeof body.code === "string" ? body.code : undefined,
  };
}

export function CartProvider({ children }: { children: ReactNode }) {
  const { user, refreshSession } = useAuth();
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [preview, setPreview] = useState<OrderPreviewResponse | null>(null);
  const [confirmationInfo, setConfirmationInfo] =
    useState<OrderConfirmResponse | null>(null);
  const [placedOrder, setPlacedOrder] = useState<OrderDetailResponse | null>(
    null
  );
  const [stage, setStage] = useState<OrderFlowStage>("editing");
  const inFlightRef = useRef(false);

  const clearFeedback = useCallback(() => {
    setError(null);
    setNotice(null);
  }, []);

  const invalidatePreview = useCallback(() => {
    setPreview(null);
    setConfirmationInfo(null);
    setStage((prev) => (prev === "placed" ? "placed" : "editing"));
  }, []);

  const refreshCart = useCallback(async () => {
    if (!user) {
      setCart(null);
      setPreview(null);
      setConfirmationInfo(null);
      setPlacedOrder(null);
      setStage("editing");
      return;
    }
    setLoading(true);
    try {
      const res = await fetch("/api/cart", {
        cache: "no-store",
        credentials: "same-origin",
      });
      if (res.status === 401) {
        await refreshSession();
        setCart(null);
        return;
      }
      if (!res.ok) {
        const err = await parseError(res, "Could not load your cart.");
        setError(err.error);
        return;
      }
      const nextCart = (await res.json()) as CartResponse;
      setCart(nextCart);
      // Invalidate any stale preview whenever backend cart_version changes.
      setPreview((curr) => {
        if (curr && curr.cart_version !== nextCart.cart_version) {
          setConfirmationInfo(null);
          setStage("editing");
          return null;
        }
        return curr;
      });
    } catch {
      setError("Network error while loading your cart.");
    } finally {
      setLoading(false);
    }
  }, [user, refreshSession]);

  useEffect(() => {
    const controller = new AbortController();
    const currentUserId = user?.id ?? null;

    if (!currentUserId) {
      return () => controller.abort();
    }

    fetch("/api/cart", {
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    })
      .then(async (res) => {
        if (controller.signal.aborted) return;
        if (res.status === 401) {
          await refreshSession();
          setCart(null);
          return;
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not load your cart.");
          setError(err.error);
          return;
        }
        const nextCart = (await res.json()) as CartResponse;
        setCart(nextCart);
        setPreview((curr) => {
          if (curr && curr.cart_version !== nextCart.cart_version) {
            setConfirmationInfo(null);
            setStage("editing");
            return null;
          }
          return curr;
        });
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError("Network error while loading your cart.");
      });

    return () => controller.abort();
  }, [user?.id, refreshSession]);

  const runMutation = useCallback(
    async (fn: () => Promise<ActionResult>): Promise<ActionResult> => {
      if (inFlightRef.current) {
        return { ok: false, error: "Please wait for the current action to finish." };
      }
      inFlightRef.current = true;
      setMutating(true);
      setError(null);
      setNotice(null);
      try {
        return await fn();
      } finally {
        inFlightRef.current = false;
        setMutating(false);
      }
    },
    []
  );

  const addItem = useCallback(
    async (dishId: string, quantity = 1): Promise<ActionResult> =>
      runMutation(async () => {
        const res = await fetch("/api/cart/items", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ dish_id: dishId, quantity }),
        });
        if (res.status === 401) {
          await refreshSession();
          const msg = "Please sign in to add dishes to your cart.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not add dish to cart.");
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }
        const updated = (await res.json()) as CartResponse;
        setCart(updated);
        setPlacedOrder(null);
        invalidatePreview();
        setStage("editing");
        setNotice("Added to your cart.");
        return { ok: true };
      }),
    [runMutation, refreshSession, invalidatePreview]
  );

  const updateQuantity = useCallback(
    async (itemId: string, quantity: number): Promise<ActionResult> =>
      runMutation(async () => {
        const res = await fetch(
          `/api/cart/items/${encodeURIComponent(itemId)}`,
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ quantity }),
          }
        );
        if (res.status === 401) {
          await refreshSession();
          const msg = "Your session has expired. Please sign in again.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not update item quantity.");
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }
        const updated = (await res.json()) as CartResponse;
        setCart(updated);
        invalidatePreview();
        setStage("editing");
        return { ok: true };
      }),
    [runMutation, refreshSession, invalidatePreview]
  );

  const removeItem = useCallback(
    async (itemId: string): Promise<ActionResult> =>
      runMutation(async () => {
        const res = await fetch(
          `/api/cart/items/${encodeURIComponent(itemId)}`,
          {
            method: "DELETE",
            credentials: "same-origin",
          }
        );
        if (res.status === 401) {
          await refreshSession();
          const msg = "Your session has expired. Please sign in again.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not remove item from cart.");
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }
        const updated = (await res.json()) as CartResponse;
        setCart(updated);
        invalidatePreview();
        setStage("editing");
        return { ok: true };
      }),
    [runMutation, refreshSession, invalidatePreview]
  );

  const clearAllItems = useCallback(
    async (): Promise<ActionResult> =>
      runMutation(async () => {
        const res = await fetch("/api/cart", {
          method: "DELETE",
          credentials: "same-origin",
        });
        if (res.status === 401) {
          await refreshSession();
          const msg = "Your session has expired. Please sign in again.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not clear your cart.");
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }
        invalidatePreview();
        setStage("editing");
        await refreshCart();
        return { ok: true };
      }),
    [runMutation, refreshSession, invalidatePreview, refreshCart]
  );

  const requestPreview = useCallback(
    async (): Promise<ActionResult> =>
      runMutation(async () => {
        const res = await fetch("/api/orders/preview", {
          method: "POST",
          credentials: "same-origin",
        });
        if (res.status === 401) {
          await refreshSession();
          const msg = "Your session has expired. Please sign in again.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }
        if (!res.ok) {
          const err = await parseError(res, "Could not preview your order.");
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }
        const prev = (await res.json()) as OrderPreviewResponse;
        setPreview(prev);
        setConfirmationInfo(null);
        setPlacedOrder(null);
        setStage("preview");
        return { ok: true };
      }),
    [runMutation, refreshSession]
  );

  const cancelPreview = useCallback(() => {
    setPreview(null);
    setConfirmationInfo(null);
    setError(null);
    setStage("editing");
  }, []);

  const approveAndPlace = useCallback(
    async (additionalConfirmation = false): Promise<ActionResult> =>
      runMutation(async () => {
        if (!preview) {
          const msg = "Please preview your order before confirming.";
          setError(msg);
          return { ok: false, error: msg, code: "confirmation_required" };
        }

        const confirmRes = await fetch("/api/orders/confirm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            confirmation_id: preview.confirmation_id,
            additional_confirmation: additionalConfirmation,
          }),
        });

        if (confirmRes.status === 401) {
          await refreshSession();
          const msg = "Your session has expired. Please sign in again.";
          setError(msg);
          return { ok: false, error: msg, code: "unauthorized" };
        }

        if (!confirmRes.ok) {
          const err = await parseError(
            confirmRes,
            "Could not confirm your order."
          );
          if (
            err.code === "confirmation_expired" ||
            err.code === "cart_version_mismatch" ||
            err.code === "confirmation_used" ||
            err.code === "preview_total_changed"
          ) {
            setPreview(null);
            setConfirmationInfo(null);
            setStage("editing");
          }
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }

        const confirmData = (await confirmRes.json()) as OrderConfirmResponse;
        setConfirmationInfo(confirmData);

        if (!confirmData.confirmation_complete) {
          // High-value order (> ₹2,000): STOP and require explicit second approval!
          setStage("awaiting_additional");
          return { ok: true };
        }

        const placeRes = await fetch("/api/orders/place", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({ confirmation_id: preview.confirmation_id }),
        });

        if (!placeRes.ok) {
          const err = await parseError(placeRes, "Could not place your order.");
          if (
            err.code === "confirmation_expired" ||
            err.code === "cart_version_mismatch" ||
            err.code === "confirmation_used"
          ) {
            setPreview(null);
            setConfirmationInfo(null);
            setStage("editing");
          }
          setError(err.error);
          return { ok: false, error: err.error, code: err.code };
        }

        const order = (await placeRes.json()) as OrderDetailResponse;
        setPlacedOrder(order);
        setPreview(null);
        setConfirmationInfo(null);
        setStage("placed");
        // Sync emptied cart from authoritative backend.
        await refreshCart();
        return { ok: true };
      }),
    [runMutation, preview, refreshSession, refreshCart]
  );

  const dismissPlacedOrder = useCallback(() => {
    setPlacedOrder(null);
    setStage("editing");
  }, []);

  const effectiveCart = user ? cart : null;
  const effectivePreview = user ? preview : null;
  const effectiveConfirmInfo = user ? confirmationInfo : null;
  const effectivePlacedOrder = user ? placedOrder : null;
  const effectiveStage: OrderFlowStage = user ? stage : "editing";
  const itemCount = effectiveCart?.total_quantity ?? 0;

  const value = useMemo<CartContextValue>(
    () => ({
      cart: effectiveCart,
      itemCount,
      loading,
      mutating,
      error,
      notice,
      preview: effectivePreview,
      confirmationInfo: effectiveConfirmInfo,
      placedOrder: effectivePlacedOrder,
      stage: effectiveStage,
      clearFeedback,
      refreshCart,
      addItem,
      updateQuantity,
      removeItem,
      clearAllItems,
      requestPreview,
      cancelPreview,
      approveAndPlace,
      dismissPlacedOrder,
    }),
    [
      effectiveCart,
      itemCount,
      loading,
      mutating,
      error,
      notice,
      effectivePreview,
      effectiveConfirmInfo,
      effectivePlacedOrder,
      effectiveStage,
      clearFeedback,
      refreshCart,
      addItem,
      updateQuantity,
      removeItem,
      clearAllItems,
      requestPreview,
      cancelPreview,
      approveAndPlace,
      dismissPlacedOrder,
    ]
  );

  return (
    <CartContext.Provider value={value}>
      {children}
    </CartContext.Provider>
  );
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) {
    throw new Error("useCart must be used inside <CartProvider>");
  }
  return ctx;
}
