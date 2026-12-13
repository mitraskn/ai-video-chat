// The login form, including the email-verification messages and "Resend" button.
// It reads ?verified= and ?reset= from the URL, so the page must wrap it in <Suspense>.
"use client";

import { LogIn, Mail } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";
import Button from "@/components/Button";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import SuccessMessage from "@/components/SuccessMessage";
import TextInput from "@/components/TextInput";
import { ApiError, login, resendVerification } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";

export default function LoginForm() {
  // ?verified=1 or ?verified=0 is added by the backend after the email link is opened
  const searchParams = useSearchParams();
  const verified = searchParams.get("verified");
  // ?reset=1 is added by the reset password page after a successful reset
  const passwordReset = searchParams.get("reset") === "1";

  const hydrated = useHydrated();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  // Show "Resend" after a 403, or when the email link was invalid/expired
  const [needsVerification, setNeedsVerification] = useState(verified === "0");
  const [resending, setResending] = useState(false);
  const [resendMessage, setResendMessage] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault(); // stop the browser from reloading the page
    setLoading(true);
    setError("");
    setResendMessage("");
    try {
      // The backend sets the httpOnly login cookie in this response
      await login(email, password);
      // A FULL page load, not router.push: cacheComponents (next.config.ts) keeps
      // visited pages in memory, possibly with a previous user's data. Loading
      // the page fresh throws all of that away, so this user only sees their own.
      // (The button keeps saying "Logging in..." until the new page appears.)
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload on purpose (see above)
      window.location.assign("/profile");
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) {
        setNeedsVerification(true); // "Please verify your email first"
      }
      setError(err instanceof Error ? err.message : "Could not log in");
      setLoading(false);
    }
  }

  async function handleResend() {
    if (!email) {
      setError("Enter your email above first");
      return;
    }
    setResending(true);
    setError("");
    setResendMessage("");
    try {
      setResendMessage(await resendVerification(email));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend the verification email");
    } finally {
      setResending(false);
    }
  }

  return (
    <Card className="w-full max-w-sm">
      <form onSubmit={handleSubmit}>
        {/* Disabled until React is ready, so early typing/clicks aren't lost (see lib/useHydrated.ts).
            min-w-0: a fieldset is otherwise never narrower than its content. */}
        <fieldset disabled={!hydrated} className="flex min-w-0 flex-col gap-4">
          <h1 className="text-2xl font-bold tracking-tight">Log in</h1>

          {verified === "1" && <SuccessMessage message="Email verified, you can log in now" />}
          {verified === "0" && <ErrorMessage message="Link invalid or expired" />}
          {passwordReset && <SuccessMessage message="Password changed, you can log in now" />}

          {/* Emails are always lowercase, so convert while typing.
              Ids are unique in the whole document ("login-..."): visited pages stay in
              memory (cacheComponents), so e.g. the sign-up form may still be there, hidden. */}
          <TextInput
            id="login-email"
            label="Email"
            type="email"
            value={email}
            onChange={(value) => setEmail(value.toLowerCase())}
            autoComplete="email"
          />
          <TextInput
            id="login-password"
            label="Password"
            type="password"
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
          />
          <Link
            href="/forgot-password"
            className="-mt-2 self-end text-sm font-medium text-muted underline underline-offset-4 hover:text-ink"
          >
            Forgot password?
          </Link>
          <ErrorMessage message={error} />
          <Button type="submit" icon={LogIn} disabled={loading}>
            {loading ? "Logging in..." : "Log in"}
          </Button>

          {needsVerification && (
            <div className="flex flex-col gap-2">
              {/* type="button" so clicking it doesn't submit the login form */}
              <Button variant="secondary" icon={Mail} onClick={handleResend} disabled={resending}>
                {resending ? "Sending..." : "Resend verification email"}
              </Button>
              <SuccessMessage message={resendMessage} />
            </div>
          )}

          <p className="text-sm text-muted">
            No account yet?{" "}
            <Link href="/signup" className="font-semibold text-ink underline underline-offset-4 hover:decoration-2">
              Sign up
            </Link>
          </p>
        </fieldset>
      </form>
    </Card>
  );
}
