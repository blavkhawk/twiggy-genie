export type SupportedDiet = "veg" | "jain" | "eggetarian" | "nonveg";

export const SUPPORTED_DIET_OPTIONS: readonly {
  value: SupportedDiet;
  label: string;
}[] = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-veg" },
];

export const COMMON_CITY_OPTIONS: readonly string[] = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Pune",
  "Chennai",
];

export const COMMON_ALLERGEN_OPTIONS: readonly string[] = [
  "dairy",
  "gluten",
  "peanut",
  "tree_nut",
  "soy",
  "egg",
  "shellfish",
];

export interface UserProfile {
  city: string;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  diet: SupportedDiet | string;
  allergens: string[];
  default_budget: string | number;
}

export interface AuthUser {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
  profile: UserProfile | null;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  city: string;
  diet: SupportedDiet;
  allergens: string[];
  default_budget: number;
}
