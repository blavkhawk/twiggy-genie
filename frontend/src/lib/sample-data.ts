import type {
  CuisineItem,
  FeatureItem,
  HowItWorksStep,
  SampleRestaurant,
} from "@/types/landing";

/**
 * Hero suggested prompt chips (interactive preview input only in Stage 6.2.1).
 */
export const HERO_PROMPT_CHIPS: readonly string[] = [
  "Something spicy",
  "Healthy meals",
  "Under ₹500",
  "Pure vegetarian options",
];

/**
 * SAMPLE DATA ONLY — Static visual preview cards for Stage 6.2.1.
 * Not connected to the live Twiggy Genie backend dataset or discovery API yet.
 */
export const SAMPLE_RESTAURANTS: readonly SampleRestaurant[] = [
  {
    id: "sample-1",
    name: "Dakshin Ember Kitchen",
    cuisine: "South Indian",
    rating: 4.7,
    priceBand: "₹₹",
    etaEstimate: "25–30 min",
    imageSrc: "/images/south-indian.jpg",
    imageAlt: "Golden Mysore masala dosa served with sambar and coconut chutney",
    tagline: "Crisp ghee roast dosas & filter-hot classics",
  },
  {
    id: "sample-2",
    name: "Copper Tandoor House",
    cuisine: "North Indian",
    rating: 4.6,
    priceBand: "₹₹₹",
    etaEstimate: "30–35 min",
    imageSrc: "/images/north-indian.jpg",
    imageAlt: "Smoky tandoori paneer tikka and dal makhani with butter naan",
    tagline: "Slow-simmered gravies & charcoal-fired breads",
  },
  {
    id: "sample-3",
    name: "Saffron Handi Co.",
    cuisine: "Biryani",
    rating: 4.8,
    priceBand: "₹₹",
    etaEstimate: "35–40 min",
    imageSrc: "/images/biryani.jpg",
    imageAlt: "Steaming saffron vegetable dum biryani topped with caramelized onions",
    tagline: "Layered dum rice sealed with whole spices",
  },
];

/**
 * Popular cuisines — exact cuisine names, no embellished labels.
 */
export const POPULAR_CUISINES: readonly CuisineItem[] = [
  {
    id: "north-indian",
    name: "North Indian",
    imageSrc: "/images/north-indian.jpg",
    imageAlt: "North Indian tandoori paneer and dal makhani spread",
  },
  {
    id: "south-indian",
    name: "South Indian",
    imageSrc: "/images/south-indian.jpg",
    imageAlt: "South Indian masala dosa with sambar and chutney",
  },
  {
    id: "chinese",
    name: "Chinese",
    imageSrc: "/images/chinese.jpg",
    imageAlt: "Chili-garlic hakka noodles and pan-seared vegetable dim sum",
  },
  {
    id: "italian",
    name: "Italian",
    imageSrc: "/images/italian.jpg",
    imageAlt: "Wood-fired blistered margherita pizza with fresh basil",
  },
  {
    id: "biryani",
    name: "Biryani",
    imageSrc: "/images/biryani.jpg",
    imageAlt: "Fragrant saffron dum biryani in a dark clay handi",
  },
  {
    id: "desserts",
    name: "Desserts",
    imageSrc: "/images/desserts.jpg",
    imageAlt: "Molten dark chocolate lava cake and saffron pistachio kulfi",
  },
];

export const WHY_TWIGGY_FEATURES: readonly FeatureItem[] = [
  {
    id: "intelligent-discovery",
    title: "Intelligent Discovery",
    description:
      "Find restaurants and meals through natural conversation instead of scrolling endless lists.",
    icon: "sparkles",
  },
  {
    id: "personalised-choices",
    title: "Personalised Choices",
    description:
      "Discover options tailored around your preferences, dietary requirements, and budget.",
    icon: "sliders",
  },
  {
    id: "smarter-ordering",
    title: "Smarter Ordering",
    description:
      "Review your selections, check listed warnings, and explicitly confirm orders with clear visibility.",
    icon: "shield-check",
  },
];

export const HOW_IT_WORKS_STEPS: readonly HowItWorksStep[] = [
  {
    number: "01",
    title: "Tell Genie",
    description: "Describe your cravings, mood, dietary preferences, and budget in plain language.",
    icon: "message",
  },
  {
    number: "02",
    title: "Discover Your Meal",
    description: "Genie explores suitable restaurants and menu options aligned with your preferences.",
    icon: "compass",
  },
  {
    number: "03",
    title: "Review & Order",
    description: "Inspect your cart summary and explicitly confirm your order before anything is placed.",
    icon: "check-circle",
  },
];
