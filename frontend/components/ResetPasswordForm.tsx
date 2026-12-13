// "Choose a new password" form, opened from the link in the reset email.
// It reads ?token= from the URL, so the page must wrap it in <Suspense>.
"use client";

import { KeyRound } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";
import Button from "@/components/Button";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import TextInput from "@/components/TextInput";
import { resetPassword } from "@/lib/api";
import { useHydrated } from "@/lib/useHydrated";

const MIN_LENGTH = 10; // same rule as sign-up (the backend checks all the rules too)
const linkStyle = "font-semibold text-ink underline underline-offset-4 hover:decoration-2";

export default function ResetPasswordForm() {
  const token = useSearchParams().get("token") ?? "";

  const hydrated = useHydrated();
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");

    // Quick checks in the browser first, so the user doesn't wait for the server
    if (newPassword.length < MIN_LENGTH) {
      setError(`New password must be at least ${MIN_LENGTH} characters`);
      return;
    }
    if (newPassword !== confirm) {
      setError("New passwords do not match");
      return;
    }

    setSaving(true);
    try {
      await resetPassword(token, newPassword);
      // A FULL page load (not router.push): the reset ended every login, also one in
      // this browser, so the navbar and the call connection must start fresh.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload on purpose (see above)
      window.location.assign("/login?reset=1");
    } catch (err) {
      // e.g. "Link invalid or expired" or a password rule from the backend
      setError(err instanceof Error ? err.message : "Could not reset the password");
      setSaving(false);
    }
  }

  // Opened without a token (e.g. the link was cut off): nothing to reset with
  if (!token) {
    return (
      <Card className="flex w-full max-w-sm flex-col gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Reset password</h1>
        <ErrorMessage message="Link invalid or expired" />
        <Link href="/forgot-password" className={linkStyle}>
          Ask for a new link
        </Link>
      </Card>
    );
  }

  return (
    <Card className="w-full max-w-sm">
      <form onSubmit={handleSubmit}>
        {/* Disabled until React is ready (see lib/useHydrated.ts). min-w-0: see LoginForm. */}
        <fieldset disabled={!hydrated} className="flex min-w-0 flex-col gap-4">
          <h1 className="text-2xl font-bold tracking-tight">Reset password</h1>
          {/* Unique ids: the profile page's change-password form may still be in memory
              (cacheComponents) with "new-password" / "confirm-password" */}
          <TextInput
            id="reset-new-password"
            label="New password"
            type="password"
            value={newPassword}
            onChange={setNewPassword}
            autoComplete="new-password"
          />
          <TextInput
            id="reset-confirm-password"
            label="Confirm password"
            type="password"
            value={confirm}
            onChange={setConfirm}
            autoComplete="new-password"
          />
          <ErrorMessage message={error} />
          <Button type="submit" icon={KeyRound} disabled={saving}>
            {saving ? "Saving..." : "Set new password"}
          </Button>
          {/* Shown with errors like an expired link, so the user can get a new one */}
          {error && (
            <Link href="/forgot-password" className={`text-sm ${linkStyle}`}>
              Ask for a new link
            </Link>
          )}
        </fieldset>
      </form>
    </Card>
  );
}
