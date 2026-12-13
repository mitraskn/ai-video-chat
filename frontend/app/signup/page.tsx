// Sign-up page: app/signup/page.tsx → /signup
"use client"; // needed because we use useState and the router

import { UserPlus } from "lucide-react";
import Link from "next/link";
import { FormEvent, useLayoutEffect, useRef, useState } from "react";
import Button from "@/components/Button";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import SuccessMessage from "@/components/SuccessMessage";
import TextInput from "@/components/TextInput";
import { signup } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";

export default function SignupPage() {
  const hydrated = useHydrated();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false); // true after a successful sign-up

  // true after a successful sign-up: the form must be emptied when the user leaves
  const resetOnLeave = useRef(false);

  // cacheComponents (next.config.ts) keeps this page in memory, hidden, when
  // the user leaves it. The cleanup function below runs at that moment, so
  // opening /signup again never shows the old "Almost done!" or the last email.
  // useLayoutEffect (not useEffect) so it happens before the page is hidden.
  // The resetOnLeave check matters: in development React also runs this cleanup
  // once right after the page first appears, which must not wipe what the user
  // is typing.
  useLayoutEffect(() => {
    return () => {
      if (!resetOnLeave.current) return;
      resetOnLeave.current = false;
      setName("");
      setEmail("");
      setPassword("");
      setError("");
      setDone(false);
    };
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault(); // stop the browser from reloading the page
    setLoading(true);
    setError("");
    try {
      await signup(name, email, password);
      setDone(true); // show "check your email" instead of the form
      resetOnLeave.current = true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign up");
    } finally {
      setLoading(false);
    }
  }

  if (done) {
    return (
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <Card className="flex w-full max-w-sm flex-col gap-4">
          <h1 className="text-2xl font-bold tracking-tight">Almost done!</h1>
          <SuccessMessage message="Check your email to verify your account" />
          <p className="text-sm text-muted">
            We sent a link to <span className="font-medium">{email}</span>. Open it, then log in.
          </p>
          <Link href="/login" className="font-semibold text-ink underline underline-offset-4 hover:decoration-2">
            Go to log in
          </Link>
        </Card>
      </main>
    );
  }

  return (
    <main className="flex flex-1 items-center justify-center px-4 py-10">
      <Card className="w-full max-w-sm">
        <form onSubmit={handleSubmit}>
          {/* Disabled until React is ready, so early typing/clicks aren't lost (see lib/useHydrated.ts).
            min-w-0: a fieldset is otherwise never narrower than its content. */}
          <fieldset disabled={!hydrated} className="flex min-w-0 flex-col gap-4">
            <h1 className="text-2xl font-bold tracking-tight">Sign up</h1>
            {/* Ids are unique in the whole document ("signup-..."): visited pages stay in
                memory (cacheComponents), so e.g. the login form may still be there, hidden. */}
            <TextInput id="signup-name" label="Name" value={name} onChange={setName} autoComplete="name" />
            {/* Emails are always lowercase, so convert while typing */}
            <TextInput
              id="signup-email"
              label="Email"
              type="email"
              value={email}
              onChange={(value) => setEmail(value.toLowerCase())}
              autoComplete="email"
            />
            <TextInput
              id="signup-password"
              label="Password"
              type="password"
              value={password}
              onChange={setPassword}
              autoComplete="new-password"
            />
            <ErrorMessage message={error} />
            <Button type="submit" icon={UserPlus} disabled={loading}>
              {loading ? "Signing up..." : "Sign up"}
            </Button>
            <p className="text-sm text-muted">
              Already have an account?{" "}
              <Link href="/login" className="font-semibold text-ink underline underline-offset-4 hover:decoration-2">
                Log in
              </Link>
            </p>
          </fieldset>
        </form>
      </Card>
    </main>
  );
}
