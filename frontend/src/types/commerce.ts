export type RestaurantSortOption = "rating" | "price" | "eta";
export type MenuSortOption = "rating" | "price" | "price_desc" | "prep_time";
export type DishVegType = "veg" | "egg" | "nonveg";

export const DATASET_CITIES: readonly string[] = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
];

export const DATASET_CUISINES: readonly string[] = [
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "North Indian",
  "Seafood",
  "South Indian",
  "Street Food",
];

export interface RestaurantEta {
  estimated_eta_mins: number;
  prep_time_mins: number;
  travel_time_mins: number;
  buffer_mins: number;
  distance_km: number | null;
  eta_basis: "distance_and_prep" | "fallback_no_coordinates";
  is_estimate: boolean;
  note: string;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string | null;
  description_untrusted: boolean;
  rating: number | null;
  price_band: number;
  open_hours: string | null;
  is_open: boolean;
  availability_status: "open" | "closed";
  is_pure_veg: boolean;
  has_veg_options: boolean;
  avg_prep_minutes: number | null;
  eta: RestaurantEta;
}

export interface RestaurantDetail extends RestaurantSummary {
  latitude: number | null;
  longitude: number | null;
  dish_count: number;
  veg_dish_count: number;
  jain_dish_count: number;
}

export interface RestaurantListResponse {
  items: RestaurantSummary[];
  total: number;
  limit: number;
  offset: number;
  applied_city: string | null;
  city_source: "query" | "profile" | "none";
}

export interface DishEligibility {
  allowed: boolean;
  diet_compatible: boolean;
  allergen_conflicts: string[];
  allergens_unverified: boolean;
  reasons: string[];
  warnings: string[];
}

export interface DishItem {
  id: string;
  restaurant_id: string;
  name: string;
  description: string | null;
  description_untrusted: boolean;
  category: string | null;
  price: string | number;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  allergen_metadata_status: "listed" | "unverified_empty";
  allergens_unverified: boolean;
  spice_level: number;
  prep_minutes: number;
  rating: number | null;
  popularity: number | null;
  eligibility: DishEligibility | null;
  warnings: string[];
}

export interface MenuRestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string | null;
  description_untrusted: boolean;
  is_open: boolean;
  availability_status: "open" | "closed";
}

export interface MenuResponse {
  restaurant: MenuRestaurantSummary;
  items: DishItem[];
  total: number;
  limit: number;
  offset: number;
  personalized_filtering_applied: boolean;
  applied_diet: string | null;
  applied_allergens: string[];
  filtering_note: string;
}

export interface CartRestaurantSummary {
  id: string;
  name: string;
  city: string;
  is_open: boolean;
  availability_status: "open" | "closed";
}

export interface CartLineItem {
  item_id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  allergens_unverified: boolean;
  quantity: number;
  unit_price: string | number;
  line_total: string | number;
  warnings: string[];
}

export interface CartResponse {
  cart_id: string | null;
  cart_version: number | null;
  status: "empty" | "active";
  restaurant: CartRestaurantSummary | null;
  items: CartLineItem[];
  item_count: number;
  total_quantity: number;
  subtotal: string | number;
  budget: string | number;
  remaining_budget: string | number;
  budget_scope: string;
  warnings: string[];
}

export interface OrderPreviewItem {
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  allergens_unverified: boolean;
  quantity: number;
  unit_price: string | number;
  line_total: string | number;
  warnings: string[];
}

export interface OrderPreviewResponse {
  is_preview: boolean;
  order_placed: boolean;
  confirmation_id: string;
  confirmation_expires_at: string;
  status: "pending_confirmation";
  cart_id: string;
  cart_version: number;
  restaurant: {
    id: string;
    name: string;
    city: string;
    is_open: boolean;
    availability_status: "open" | "closed";
    description_untrusted: boolean;
  };
  items: OrderPreviewItem[];
  item_count: number;
  total_quantity: number;
  subtotal: string | number;
  total: string | number;
  total_scope: string;
  budget: string | number;
  remaining_budget: string | number;
  high_value_threshold: string | number;
  requires_additional_confirmation: boolean;
  confirmation_complete: boolean;
  warnings: string[];
  unverified_allergen_warnings: string[];
}

export interface OrderConfirmResponse {
  order_placed: boolean;
  confirmation_consumed: boolean;
  status: "awaiting_additional_confirmation" | "confirmed";
  message: string;
  cart_id: string;
  cart_version: number;
  confirmation_expires_at: string;
  confirmed_at: string;
  additional_confirmed_at: string | null;
  subtotal: string | number;
  total: string | number;
  total_scope: string;
  high_value_threshold: string | number;
  requires_additional_confirmation: boolean;
  confirmation_complete: boolean;
  warnings: string[];
}

export interface OrderItemSnapshot {
  id: string;
  dish_id: string | null;
  dish_name: string;
  quantity: number;
  unit_price: string | number;
  total_price: string | number;
}

export interface OrderDetailResponse {
  id: string;
  status: string;
  restaurant: {
    id: string;
    name: string;
    city: string;
  };
  items: OrderItemSnapshot[];
  item_count: number;
  total_quantity: number;
  subtotal: string | number;
  delivery_fee: string | number;
  total: string | number;
  total_scope: string;
  delivery_address: string | null;
  created_at: string;
  updated_at: string;
}

export interface OrderStatusEventItem {
  id: string;
  previous_status: string | null;
  new_status: string;
  changed_at: string;
  source: string;
}

export interface OrderSummaryItem {
  id: string;
  status: string;
  restaurant: {
    id: string;
    name: string;
    city: string;
  };
  item_count: number;
  total_quantity: number;
  subtotal: string | number;
  delivery_fee: string | number;
  total: string | number;
  created_at: string;
  updated_at: string;
}

export interface OrderListResponse {
  items: OrderSummaryItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface OrderCancelResponse {
  order_id: string;
  previous_status: string;
  status: "CANCELLED";
  cancelled_at: string;
  message: string;
  refund_note: string;
  status_history: OrderStatusEventItem[];
}

export interface OrderTrackResponse {
  order_id: string;
  status: string;
  next_expected_status: string | null;
  is_cancellable: boolean;
  is_simulated: boolean;
  simulation_note: string;
  restaurant: {
    id: string;
    name: string;
    city: string;
  };
  items: OrderItemSnapshot[];
  subtotal: string | number;
  delivery_fee: string | number;
  total: string | number;
  delivery_address: string | null;
  placed_at: string;
  last_updated_at: string;
  eta: {
    original_estimated_eta_mins: number;
    remaining_estimated_mins: number;
    eta_basis: string;
    is_estimate: boolean;
    note: string;
  };
  status_history: OrderStatusEventItem[];
}
