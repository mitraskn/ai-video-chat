// Profile page: app/profile/page.tsx → /profile
"use client"; // needed because we use useState/useEffect and the router

import { BadgeCheck, Calendar, KeyRound, MapPin, Pencil, Phone, Users, Video } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Avatar from "@/components/Avatar";
import Badge from "@/components/Badge";
import Button from "@/components/Button";
import Card from "@/components/Card";
import ChangePasswordForm from "@/components/ChangePasswordForm";
import EditProfileForm from "@/components/EditProfileForm";
import ErrorMessage from "@/components/ErrorMessage";
import PageShell from "@/components/PageShell";
import SuccessMessage from "@/components/SuccessMessage";
import { ApiError, getProfile, Profile } from "@/lib/api";

// "2026-11-22T10:00:00" → "November 2026"
function joinedText(createdAt: string): string {
  return new Date(createdAt).toLocaleDateString(undefined, { month: "long", year: "numeric" });
}

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

  // Load the profile once when the page opens
  useEffect(() => {
    getProfile()
      .then((p) => {
        setProfile(p);
        setLoading(false);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          // Not logged in: go to the login page (keep showing "Loading..." meanwhile).
          // replace() instead of push() so "Back" doesn't return to this page.
          router.replace("/login");
          return;
        }
        setError(err.message);
        setLoading(false);
      });
  }, [router]);

  if (loading) return <p className="p-4">Loading...</p>;
  if (!profile)
    return (
      <PageShell title="My profile">
        <ErrorMessage message={error} />
      </PageShell>
    );

  return (
    <PageShell title="My profile">
      <Card className="flex flex-col gap-6">
        {/* Avatar + details: side by side on wide screens, stacked on phones */}
        <div className="flex flex-col items-center gap-4 text-center sm:flex-row sm:items-start sm:text-left">
          <Avatar name={profile.name} size="lg" />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-center justify-center gap-2 sm:justify-start">
              <h2 className="truncate text-xl font-semibold" data-testid="profile-name">
                {profile.name}
              </h2>
              {profile.is_verified && (
                <Badge tone="green" icon={BadgeCheck}>
                  Verified
                </Badge>
              )}
            </div>
            <p className="truncate text-sm text-muted" data-testid="profile-email">
              {profile.email}
            </p>
            <p className="flex items-center justify-center gap-1 text-sm text-muted sm:justify-start">
              <Calendar size={14} aria-hidden="true" />
              Joined {joinedText(profile.created_at)}
            </p>
          </div>
          {!editing && (
            <Button
              variant="secondary"
              icon={Pencil}
              onClick={() => {
                setEditing(true);
                setSaved("");
              }}
            >
              Edit profile
            </Button>
          )}
        </div>

        {editing ? (
          <EditProfileForm
            profile={profile}
            onSaved={(updated) => {
              setProfile(updated);
              setEditing(false);
              setSaved("Profile saved");
            }}
            onCancel={() => setEditing(false)}
          />
        ) : (
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium tracking-wide text-muted uppercase">Bio</dt>
              <dd className="mt-1" data-testid="profile-bio">
                {profile.bio ?? <span className="text-muted italic">No bio yet</span>}
              </dd>
            </div>
            <div>
              <dt className="flex items-center gap-1 text-xs font-medium tracking-wide text-muted uppercase">
                <MapPin size={12} aria-hidden="true" />
                City
              </dt>
              <dd className="mt-1" data-testid="profile-city">
                {profile.city ?? <span className="text-muted italic">No city</span>}
              </dd>
            </div>
          </dl>
        )}
        <SuccessMessage message={saved} />
      </Card>

      {/* Counts */}
      {/* Phones: 3 narrow columns still fit because each card is just a number + label */}
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <Card className="flex flex-col items-center text-center">
          <Users size={20} aria-hidden="true" className="mb-1 text-muted" />
          <p className="text-3xl font-bold" data-testid="friends-count">
            {profile.friends_count}
          </p>
          <p className="text-sm text-muted">Friends</p>
        </Card>
        <Card className="flex flex-col items-center text-center">
          <Video size={20} aria-hidden="true" className="mb-1 text-muted" />
          <p className="text-3xl font-bold" data-testid="video-calls-count">
            {profile.video_calls_count}
          </p>
          <p className="text-sm text-muted">Video calls</p>
        </Card>
        <Card className="flex flex-col items-center text-center">
          <Phone size={20} aria-hidden="true" className="mb-1 text-muted" />
          <p className="text-3xl font-bold" data-testid="audio-calls-count">
            {profile.audio_calls_count}
          </p>
          <p className="text-sm text-muted">Audio calls</p>
        </Card>
      </div>

      <Card className="flex flex-col gap-4">
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <KeyRound size={18} aria-hidden="true" className="text-muted" />
          Change password
        </h2>
        <ChangePasswordForm />
      </Card>
    </PageShell>
  );
}
