// Login page: app/login/page.tsx → /login
import { Suspense } from "react";
import LoginForm from "@/components/LoginForm";

export default function LoginPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-10">
      {/* LoginForm reads ?verified= and ?reset= from the URL (useSearchParams), which Next.js
          only allows inside a <Suspense> boundary. The fallback shows meanwhile. */}
      <Suspense fallback={<p>Loading...</p>}>
        <LoginForm />
      </Suspense>
    </main>
  );
}
