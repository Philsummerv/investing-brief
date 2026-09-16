"use client";

import Link from "next/link";
import { useActionState } from "react";
import { login, signup, type AuthState } from "@/app/(auth)/actions";
import { Alert, Button, CheckboxRow, Field, Input } from "@/components/ui";
import { DISCLAIMER_LONG, EMAIL_SIGNUP_CONSENT_TEXT } from "@/lib/constants";

export function LoginForm({ next }: { next?: string }) {
  const [state, action, pending] = useActionState<AuthState, FormData>(login, undefined);

  return (
    <form action={action} className="space-y-4">
      {next ? <input type="hidden" name="next" value={next} /> : null}
      {state?.error ? <Alert tone="error">{state.error}</Alert> : null}
      <Field label="Email" htmlFor="email">
        <Input id="email" name="email" type="email" autoComplete="email" required defaultValue={state?.email} />
      </Field>
      <Field label="Password" htmlFor="password">
        <Input id="password" name="password" type="password" autoComplete="current-password" required minLength={8} />
      </Field>
      <Button type="submit" className="w-full" disabled={pending}>
        {pending ? "Logging in…" : "Log in"}
      </Button>
      <p className="text-center text-sm text-stone-600">
        New here?{" "}
        <Link href="/signup" className="font-medium text-emerald-800 underline underline-offset-2">
          Create an account
        </Link>
      </p>
    </form>
  );
}

export function SignupForm({ invite }: { invite: string }) {
  const [state, action, pending] = useActionState<AuthState, FormData>(signup, undefined);

  if (state?.message) {
    return (
      <div className="space-y-4">
        <Alert tone="success">{state.message}</Alert>
        <Link href="/login" className="text-sm font-medium text-emerald-800 underline underline-offset-2">
          Go to log in
        </Link>
      </div>
    );
  }

  const errors = state?.fieldErrors ?? {};
  const legalLink = "underline underline-offset-2";

  return (
    <form action={action} className="space-y-4">
      {/* Kept through validation errors: the invite token lives in a hidden field. */}
      <input type="hidden" name="invite" value={invite} />
      {state?.error ? <Alert tone="error">{state.error}</Alert> : null}
      <Field label="Email" htmlFor="email" error={errors.email}>
        <Input
          id="email"
          name="email"
          type="email"
          autoComplete="email"
          required
          defaultValue={state?.email}
          aria-invalid={Boolean(errors.email)}
        />
      </Field>
      <Field label="Password" htmlFor="password" hint="At least 8 characters." error={errors.password}>
        <Input
          id="password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={8}
          aria-invalid={Boolean(errors.password)}
        />
      </Field>

      <div className="rounded-md border border-stone-200 bg-stone-50 p-3 text-sm leading-relaxed text-stone-700">
        <p className="mb-1 font-semibold">Disclaimer</p>
        <p>{DISCLAIMER_LONG}</p>
      </div>

      {/* Label text must match TERMS_CONSENT_TEXT / DISCLAIMER_CHECKBOX_TEXT exactly (links don't change it). */}
      <div>
        <CheckboxRow
          name="terms"
          required
          aria-invalid={Boolean(errors.terms)}
          aria-describedby={errors.terms ? "terms-error" : undefined}
          label={
            <>
              I agree to the Investing Brief{" "}
              <Link href="/legal/terms" target="_blank" className={legalLink}>
                Terms of Service
              </Link>{" "}
              and{" "}
              <Link href="/legal/privacy" target="_blank" className={legalLink}>
                Privacy Policy
              </Link>
              .<span className="sr-only"> (links open in a new tab)</span>
            </>
          }
        />
        {errors.terms ? (
          <p id="terms-error" className="ml-7 mt-1 text-xs text-red-700">
            {errors.terms}
          </p>
        ) : null}
      </div>
      <div>
        <CheckboxRow
          name="disclaimer"
          required
          aria-invalid={Boolean(errors.disclaimer)}
          aria-describedby={errors.disclaimer ? "disclaimer-error" : undefined}
          label={
            <>
              I understand that Investing Brief provides educational information only, is not investment, tax, or
              legal advice, and does not tell me what to buy, sell, or hold. I have read the{" "}
              <Link href="/legal/disclaimer" target="_blank" className={legalLink}>
                Disclaimer
              </Link>
              .
            </>
          }
        />
        {errors.disclaimer ? (
          <p id="disclaimer-error" className="ml-7 mt-1 text-xs text-red-700">
            {errors.disclaimer}
          </p>
        ) : null}
      </div>

      <Button type="submit" className="w-full" disabled={pending}>
        {pending ? "Creating account…" : "Create account"}
      </Button>
      <p className="text-xs leading-relaxed text-stone-600">{EMAIL_SIGNUP_CONSENT_TEXT}</p>
      <p className="text-center text-sm text-stone-600">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-emerald-800 underline underline-offset-2">
          Log in
        </Link>
      </p>
    </form>
  );
}
