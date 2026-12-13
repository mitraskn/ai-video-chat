// "Forgot password?" form: the user enters their email and gets a reset link.
// Uses POST /forgot-password, which always answers with the same message.
"use client";

import { Mail } from "lucide-react";
import Link from "next/link";
import { FormEvent, useState } from "react";
import Button from "@/components/Button";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import SuccessMessage from "@/components/SuccessMessage";
import TextInput from "@/components/TextInput";
import { forgotPassword } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";

export default function ForgotPasswordForm() {
  const hydrated = useHydrated();
  const [email, setEmail] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault(); // stop the browser from reloading the page
    setSending(true);
    setError("");
    setMessage("");
    try {
      setMessage(await forgotPassword(email));
    } catch (err) {
      // e.g. 429 "Please wait 2 min before asking for another email."
      setError(err instanceof Error ? err.message : "Could not send the reset email");
    } finally {
      setSending(false);
    }
  }

  return (
    <Card className="w-full max-w-sm">
      <form onSubmit={handleSubmit}>
        {/* Disabled until React is ready, so early typing/clicks aren't lost (see lib/useHydrated.ts).
            min-w-0: a fieldset is otherwise never narrower than its content. */}
        <fieldset disabled={!hydrated} className="flex min-w-0 flex-col gap-4">
          <h1 className="text-2xl font-bold tracking-tight">Forgot password</h1>
          <p className="text-sm text-muted">Enter your email and we will send you a link to choose a new password.</p>
          {/* Emails are always lowercase, so convert while typing */}
          {/* Ids must be unique in the whole document: visited pages stay in memory
              (cacheComponents), so the login page's "email" input may still be there */}
          <TextInput
            id="forgot-email"
            label="Email"
            type="email"
            value={email}
            onChange={(value) => setEmail(value.toLowerCase())}
            autoComplete="email"
          />
          <ErrorMessage message={error} />
          <SuccessMessage message={message} />
          <Button type="submit" icon={Mail} disabled={sending}>
            {sending ? "Sending..." : "Send reset link"}
          </Button>
          <p className="text-sm text-muted">
            Remembered it?{" "}
            <Link href="/login" className="font-semibold text-ink underline underline-offset-4 hover:decoration-2">
              Back to log in
            </Link>
          </p>
        </fieldset>
      </form>
    </Card>
  );
}
