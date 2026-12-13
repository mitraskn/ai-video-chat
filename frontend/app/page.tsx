// Home page: app/page.tsx → /
// Logged out: headline, Sign up / Log in, and 3 feature cards.
// Logged in: welcome banner, waiting friend requests, quick actions, last 3 calls.
"use client"; // needed because we use useState/useEffect

import { ArrowRight, History, Inbox, LogIn, Sparkles, User, UserPlus, Users, Video } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { buttonStyles } from "@/components/Button";
import CallItem from "@/components/CallItem";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import Highlight from "@/components/Highlight";
import IconCard from "@/components/IconCard";
import Section from "@/components/Section";
import { ApiError, CallRecord, getCalls, getIncomingRequests, getProfile, Profile } from "@/lib/api";

const RECENT_CALLS = 3; // how many calls the home page shows

// Data for the logged-in home page
type Dashboard = {
  profile: Profile;
  waitingRequests: number;
  recentCalls: CallRecord[];
};

function LoggedOutHome() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-12 px-4 py-12 sm:py-20">
      <div className="flex flex-col items-center gap-6 text-center">
        <h1 className="max-w-2xl text-4xl font-bold tracking-tight sm:text-5xl">
          Video calls with <Highlight>AI summaries</Highlight>
        </h1>
        <p className="max-w-xl text-lg text-muted">
          Call your friends, then read a short summary of what you talked about.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Link href="/signup" className={buttonStyles("primary")}>
            <UserPlus size={16} aria-hidden="true" />
            Sign up
          </Link>
          <Link href="/login" className={buttonStyles("secondary")}>
            <LogIn size={16} aria-hidden="true" />
            Log in
          </Link>
        </div>
      </div>

      <section aria-label="Features" className="grid gap-4 sm:grid-cols-3">
        <IconCard icon={Video} title="Video calls" text="One-to-one video or audio calls, right in your browser." />
        <IconCard icon={Users} title="Friends" text="Find people, send friend requests and call only your friends." />
        <IconCard icon={Sparkles} title="AI summaries" text="Every recorded call gets a short AI summary afterwards." />
      </section>
    </main>
  );
}

function LoggedInHome({ data, error }: { data: Dashboard; error: string }) {
  const { profile, waitingRequests, recentCalls } = data;
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 px-4 py-6 sm:py-10">
      {/* Welcome banner */}
      <Card className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Welcome back, {profile.name}!</h1>
          <p className="text-muted">
            You have {profile.friends_count} {profile.friends_count === 1 ? "friend" : "friends"},{" "}
            {profile.video_calls_count} {profile.video_calls_count === 1 ? "video call" : "video calls"} and{" "}
            {profile.audio_calls_count} {profile.audio_calls_count === 1 ? "audio call" : "audio calls"}.
          </p>
        </div>
        {/* Waiting friend requests: a link when there are some, quiet text otherwise */}
        {waitingRequests > 0 ? (
          <Link href="/friends" className={buttonStyles("primary")} data-testid="waiting-requests">
            <Inbox size={16} aria-hidden="true" />
            {waitingRequests} friend {waitingRequests === 1 ? "request" : "requests"} waiting
          </Link>
        ) : (
          <p className="flex items-center gap-2 text-sm text-muted" data-testid="waiting-requests">
            <Inbox size={16} aria-hidden="true" />
            No friend requests waiting
          </p>
        )}
      </Card>

      <ErrorMessage message={error} />

      {/* Quick actions */}
      <section aria-label="Quick actions" className="grid gap-4 sm:grid-cols-3">
        <IconCard icon={Users} title="Friends" text="Call a friend or answer requests." href="/friends" />
        <IconCard icon={History} title="Call history" text="Past calls and their AI summaries." href="/calls" />
        <IconCard icon={User} title="Profile" text="Your details and password." href="/profile" />
      </section>

      {/* Last few calls */}
      <Section
        id="recent"
        title="Recent calls"
        icon={History}
        action={
          recentCalls.length > 0 && (
            <Link href="/calls" className="flex items-center gap-1 text-sm font-semibold underline underline-offset-4">
              See all
              <ArrowRight size={14} aria-hidden="true" />
            </Link>
          )
        }
      >
        {recentCalls.length === 0 ? (
          <p className="text-sm text-muted">No calls yet</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {recentCalls.map((call) => (
              <CallItem key={call.id} call={call} compact />
            ))}
          </ul>
        )}
      </Section>
    </main>
  );
}

export default function Home() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [checking, setChecking] = useState(true); // still asking the backend
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      let profile: Profile;
      try {
        profile = await getProfile();
      } catch {
        setChecking(false); // any error = treat as logged out
        return;
      }
      try {
        // Both at the same time; the calls come newest first from the backend
        const [requests, calls] = await Promise.all([getIncomingRequests(), getCalls()]);
        setData({ profile, waitingRequests: requests.length, recentCalls: calls.slice(0, RECENT_CALLS) });
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setChecking(false); // logged out in the meantime
          return;
        }
        // Still show the welcome banner, plus the error
        setData({ profile, waitingRequests: 0, recentCalls: [] });
        setError(err instanceof Error ? err.message : "Could not load your calls");
      }
      setChecking(false);
    }
    load();
  }, []);

  if (checking) return <p className="p-4">Loading...</p>;
  return data ? <LoggedInHome data={data} error={error} /> : <LoggedOutHome />;
}
