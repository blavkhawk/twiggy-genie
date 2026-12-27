export interface SampleRestaurant {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  priceBand: string;
  etaEstimate: string;
  imageSrc: string;
  imageAlt: string;
  tagline: string;
}

export interface CuisineItem {
  id: string;
  name: string;
  imageSrc: string;
  imageAlt: string;
}

export interface FeatureItem {
  id: string;
  title: string;
  description: string;
  icon: "sparkles" | "sliders" | "shield-check";
}

export interface HowItWorksStep {
  number: string;
  title: string;
  description: string;
  icon: "message" | "compass" | "check-circle";
}
