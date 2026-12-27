import { Navbar } from "@/components/layout/Navbar";
import { Footer } from "@/components/layout/Footer";
import { HeroSection } from "@/components/landing/HeroSection";
import { TrendingRestaurants } from "@/components/landing/TrendingRestaurants";
import { PopularCuisines } from "@/components/landing/PopularCuisines";
import { WhyTwiggy } from "@/components/landing/WhyTwiggy";
import { HowItWorks } from "@/components/landing/HowItWorks";

export default function HomePage() {
  return (
    <div className="min-h-screen bg-[#080808] text-white">
      <Navbar />
      <main id="main-content">
        <HeroSection />
        <TrendingRestaurants />
        <PopularCuisines />
        <WhyTwiggy />
        <HowItWorks />
      </main>
      <Footer />
    </div>
  );
}
