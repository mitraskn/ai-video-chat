// Reset password page: app/reset-password/page.tsx → /reset-password?token=...
// Opened from the link in the "Reset your password" email.
import type { Metadata } from "next";
import { Suspense } from "react";
import ResetPasswordForm from "@/components/ResetPasswordForm";

// Tab title: "Reset password - AI Video & Audio Chat" (template in app/layout.tsx)
export const metadata: Metadata = { title: "Reset password" };

export default function ResetPasswordPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-10">
      {/* ResetPasswordForm reads ?token= from the URL (useSearchParams), which
          Next.js only allows inside a <Suspense> boundary. */}
      <Suspense fallback={<p>Loading...</p>}>
        <ResetPasswordForm />
      </Suspense>
    </main>
  );
}
