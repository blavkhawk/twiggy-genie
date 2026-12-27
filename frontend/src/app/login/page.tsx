import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthShell } from "@/components/auth/AuthShell";
import { LoginForm } from "@/components/auth/LoginForm";

export const metadata: Metadata = {
  title: "Sign In | Twiggy Genie",
  description: "Sign in to Twiggy Genie and discover your next meal.",
};

interface LoginPageProps {
  searchParams: Promise<{ next?: string; registered?: string }>;
}

async function LoginFormContainer({ searchParams }: LoginPageProps) {
  const params = await searchParams;
  return (
    <LoginForm
      nextPath={typeof params.next === "string" ? params.next : "/chat"}
      registeredNotice={params.registered === "1"}
    />
  );
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  return (
    <AuthShell
      imageSrc="/images/north-indian.jpg"
      imageAlt="Smoky tandoori paneer tikka and creamy dal makhani on dark obsidian stone"
      headline="Your next craving is just a conversation away."
      supportingText="Sign in and let Genie discover something delicious for you."
    >
      <Suspense fallback={<LoginForm />}>
        <LoginFormContainer searchParams={searchParams} />
      </Suspense>
    </AuthShell>
  );
}
