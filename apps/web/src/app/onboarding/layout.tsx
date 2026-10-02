import { OnboardingSteps } from "@/app/onboarding/steps";

export default function OnboardingLayout({ children }: LayoutProps<"/onboarding">) {
  return (
    <div className="mx-auto max-w-4xl">
      <OnboardingSteps />
      {children}
    </div>
  );
}
