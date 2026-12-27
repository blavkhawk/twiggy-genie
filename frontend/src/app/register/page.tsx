import type { Metadata } from "next";
import { AuthShell } from "@/components/auth/AuthShell";
import { RegisterForm } from "@/components/auth/RegisterForm";

export const metadata: Metadata = {
  title: "Create Account | Twiggy Genie",
  description: "Create your Twiggy Genie account with your dietary preferences.",
};

export default function RegisterPage() {
  return (
    <AuthShell
      imageSrc="/images/biryani.jpg"
      imageAlt="Fragrant saffron dum biryani in a dark clay handi with warm golden rim light"
      headline="Good food. Great discoveries. One Genie."
      supportingText="Create your account and save your city, diet, allergen, and budget preferences once."
    >
      <RegisterForm />
    </AuthShell>
  );
}
