// Call history page: app/calls/page.tsx → /calls
"use client"; // needed because we use useState/useEffect and the router

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { History } from "lucide-react";
import CallItem from "@/components/CallItem";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import PageShell from "@/components/PageShell";
import { ApiError, CallRecord, getCalls } from "@/lib/api";

const POLL_MS = 5000; // while a summary is being made, check again every 5 seconds

export default function CallsPage() {
  const router = useRouter();
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const anyProcessing = calls.some((c) => c.summary_status === "processing");

  // Load the calls when the page opens, and again every few seconds while a
  // summary is still being made (so it appears without reloading the page)
  useEffect(() => {
    function load() {
      getCalls()
        .then((list) => {
          setCalls(list);
          setError("");
          setLoading(false);
        })
        .catch((err) => {
          if (err instanceof ApiError && err.status === 401) {
            router.replace("/login"); // keep showing "Loading..." meanwhile
            return;
          }
          setError(err.message);
          setLoading(false);
        });
    }
    if (loading) load(); // first load
    if (!anyProcessing) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer); // stop when the page closes or nothing is processing
  }, [anyProcessing, loading, router]);

  if (loading) return <p className="p-4">Loading...</p>;

  return (
    <PageShell title="Call history">
      <ErrorMessage message={error} />

      {calls.length === 0 && !error ? (
        <Card className="flex items-center gap-3 text-sm text-muted">
          <History size={18} aria-hidden="true" />
          No calls yet
        </Card>
      ) : (
        <ul className="flex flex-col gap-3">
          {calls.map((call) => (
            <CallItem key={call.id} call={call} />
          ))}
        </ul>
      )}
    </PageShell>
  );
}
