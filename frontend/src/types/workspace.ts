export interface ConversationListItem {
  id: string;
  title: string;
  updatedAtLabel: string;
}

export type WorkspaceMessageRole = "user" | "assistant";

export type ToolActivityStatus = "running" | "completed" | "failed" | "blocked";

export interface ToolActivityItem {
  id: string;
  toolName: string;
  status: ToolActivityStatus;
  arguments?: Record<string, unknown>;
  resultSummary?: Record<string, unknown>;
  errorCode?: string | null;
  message?: string | null;
  actionHint?: string | null;
  startedAtPerf?: number;
  durationMs?: number;
}

export interface TurnTimings {
  firstSseMs?: number;
  firstDeltaMs?: number;
  totalMs?: number;
}

export interface ConfirmationNotice {
  stage: "initial" | "additional" | "none";
  requiresAdditionalConfirmation: boolean;
  previewTotal: string | null;
  expiresAt?: string | null;
  warnings?: string[];
  message?: string | null;
}

export interface PlacedOrderNotice {
  orderId: string;
  status: string;
  total: string | null;
}

export interface WorkspaceMessage {
  id: string;
  role: WorkspaceMessageRole;
  content: string;
  timestamp: string;
  isStreaming?: boolean;
  toolActivities?: ToolActivityItem[];
  clarificationRequired?: boolean;
  confirmationNotice?: ConfirmationNotice | null;
  orderPlaced?: PlacedOrderNotice | null;
  errorMessage?: string | null;
  interrupted?: boolean;
  retryPrompt?: string | null;
  retryBlockedReason?: string | null;
  timings?: TurnTimings;
}

export interface CartLineItemSlot {
  itemId: string;
  dishId: string;
  dishName: string;
  restaurantName: string;
  imageSrc?: string;
  quantity: number;
  unitPrice: string;
  lineTotal: string;
}

export interface OrderSummarySlots {
  subtotal: string | null;
  deliveryFee: string | null;
  taxes: string | null;
  total: string | null;
}

export type OrderProgressStepKey =
  | "search"
  | "menu"
  | "cart"
  | "preview"
  | "place";

export const WORKSPACE_SUGGESTIONS: readonly string[] = [
  "Find vegetarian food under ₹500.",
  "Show me spicy food nearby.",
  "Find Jain-friendly restaurants.",
  "I want something healthy.",
  "Show me popular biryani options.",
];

export const ORDER_PROGRESS_STEPS: readonly {
  key: OrderProgressStepKey;
  label: string;
}[] = [
  { key: "search", label: "Search restaurants" },
  { key: "menu", label: "Explore menu" },
  { key: "cart", label: "Add to cart" },
  { key: "preview", label: "Preview order" },
  { key: "place", label: "Place order" },
];
