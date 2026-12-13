// Forgot password page: app/forgot-password/page.tsx → /forgot-password
import type { Metadata } from "next";
import ForgotPasswordForm from "@/components/ForgotPasswordForm";

// Tab title: "Forgot password - AI Video & Audio Chat" (template in app/layout.tsx)
export const metadata: Metadata = { title: "Forgot password" };

export default function ForgotPasswordPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-10">
      <ForgotPasswordForm />
    </main>
  );
}
