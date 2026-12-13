// Change password form: current, new and confirm. Uses POST /profile/change-password.
"use client";

import { KeyRound } from "lucide-react";
import { FormEvent, useState } from "react";
import Button from "@/components/Button";
import ErrorMessage from "@/components/ErrorMessage";
import SuccessMessage from "@/components/SuccessMessage";
import TextInput from "@/components/TextInput";
import { changePassword } from "@/lib/api";
import { connect, disconnect } from "@/lib/socket";

const MIN_LENGTH = 10; // same rule as sign-up (the backend checks it too)

export default function ChangePasswordForm() {
  const [current, setCurrent] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");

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
      await changePassword(current, newPassword);
      // The new password ended all old logins, and the server closed this tab's
      // call connection too. Open a new one with the fresh cookie, so incoming
      // calls keep working here.
      disconnect();
      connect();
      setSuccess("Password changed");
      // Clear the boxes so the passwords don't stay on screen
      setCurrent("");
      setNewPassword("");
      setConfirm("");
    } catch (err) {
      // e.g. "Current password is incorrect" from the backend
      setError(err instanceof Error ? err.message : "Could not change password");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      <TextInput
        id="current-password"
        label="Current password"
        type="password"
        value={current}
        onChange={setCurrent}
        autoComplete="current-password"
      />
      <TextInput
        id="new-password"
        label="New password"
        type="password"
        value={newPassword}
        onChange={setNewPassword}
        autoComplete="new-password"
      />
      <TextInput
        id="confirm-password"
        label="Confirm new password"
        type="password"
        value={confirm}
        onChange={setConfirm}
        autoComplete="new-password"
      />
      <ErrorMessage message={error} />
      <SuccessMessage message={success} />
      <div>
        <Button type="submit" icon={KeyRound} disabled={saving}>
          {saving ? "Changing..." : "Change password"}
        </Button>
      </div>
    </form>
  );
}
