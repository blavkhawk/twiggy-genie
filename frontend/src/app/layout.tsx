import type { Metadata } from "next";
import { Inter, Outfit } from "next/font/google";
import { AuthProvider } from "@/components/providers/AuthProvider";
import { CartProvider } from "@/components/providers/CartProvider";
import { MotionProvider } from "@/components/providers/MotionProvider";
import "./globals.css";

const outfit = Outfit({
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
  variable: "--font-outfit",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Twiggy Genie — Cravings meet intelligence.",
  description:
    "Meet Genie — your personal AI food companion. Discover restaurants, decide confidently, and order smarter.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${outfit.variable} ${inter.variable} dark`}>
      <body className="min-h-screen bg-[#080808] text-white antialiased selection:bg-[#FF6B24]/30 selection:text-white">
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>
        <AuthProvider>
          <CartProvider>
            <MotionProvider>{children}</MotionProvider>
          </CartProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
