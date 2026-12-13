// Friends page: app/friends/page.tsx → /friends
// Four sections: My friends, Requests received, Requests sent, Find people.
"use client"; // needed because we use useState/useEffect and the router

import { Check, Clock, Inbox, Phone, Search, Send, UserPlus, Users, Video, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import Badge from "@/components/Badge";
import Button from "@/components/Button";
import { useCall } from "@/components/CallProvider";
import ErrorMessage from "@/components/ErrorMessage";
import PageShell from "@/components/PageShell";
import PersonCard from "@/components/PersonCard";
import Section from "@/components/Section";
import { inputStyles } from "@/components/TextInput";
import {
  acceptFriendRequest,
  ApiError,
  Friend,
  FriendRequest,
  getFriends,
  getIncomingRequests,
  getOutgoingRequests,
  Person,
  rejectFriendRequest,
  searchUsers,
  sendFriendRequest,
} from "@/lib/api";

// Badge shown instead of the "Add friend" button
const STATUS_BADGE = {
  request_sent: { text: "Request sent", tone: "amber" },
  request_received: { text: "Sent you a request", tone: "accent" },
  friends: { text: "Added as friends", tone: "green" },
} as const;

// Grey "nothing here" text
function EmptyText({ children }: { children: string }) {
  return <p className="text-sm text-muted">{children}</p>;
}

// Load all four lists at the same time
function loadLists(search: string) {
  return Promise.all([getFriends(), getIncomingRequests(), getOutgoingRequests(), searchUsers(search)]);
}

export default function FriendsPage() {
  const router = useRouter();
  const [friends, setFriends] = useState<Friend[]>([]);
  const [received, setReceived] = useState<FriendRequest[]>([]);
  const [sent, setSent] = useState<FriendRequest[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [searchText, setSearchText] = useState(""); // what is in the search box
  const [activeSearch, setActiveSearch] = useState(""); // the search of the shown list
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [busy, setBusy] = useState(""); // which button is waiting, e.g. "add-5"
  const [error, setError] = useState("");
  const { call, startCall } = useCall();
  // Can't start a new call while one is ringing or running
  const inCall = call.phase !== "idle" && call.phase !== "ended";

  // Show an error, or go to the login page if the user isn't logged in (401)
  const handleError = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Something went wrong");
    },
    [router],
  );

  function showLists([f, r, s, p]: Awaited<ReturnType<typeof loadLists>>) {
    setFriends(f);
    setReceived(r);
    setSent(s);
    setPeople(p);
  }

  // Load everything once when the page opens
  // (State is only set inside .then/.catch, i.e. after the data arrives.)
  useEffect(() => {
    loadLists("")
      .then((lists) => {
        const [f, r, s, p] = lists;
        setFriends(f);
        setReceived(r);
        setSent(s);
        setPeople(p);
        setLoading(false);
      })
      .catch((err) => {
        handleError(err);
        // On 401 we keep showing "Loading..." while going to /login
        if (!(err instanceof ApiError && err.status === 401)) setLoading(false);
      });
  }, [handleError]);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    setSearching(true);
    setError("");
    try {
      setPeople(await searchUsers(searchText));
      setActiveSearch(searchText);
    } catch (err) {
      handleError(err);
    } finally {
      setSearching(false);
    }
  }

  // Run one button action, then reload all lists so every section is up to date
  async function runAction(key: string, action: () => Promise<unknown>) {
    setBusy(key);
    setError("");
    try {
      await action();
      showLists(await loadLists(activeSearch));
    } catch (err) {
      handleError(err);
    } finally {
      setBusy("");
    }
  }

  if (loading) return <p className="p-4">Loading...</p>;

  return (
    <PageShell title="Friends">
      <ErrorMessage message={error} />

      <Section id="friends" title="My friends" icon={Users} count={friends.length}>
        {friends.length === 0 ? (
          <EmptyText>No friends yet</EmptyText>
        ) : (
          <ul className="flex flex-col gap-2">
            {friends.map((friend) => (
              <PersonCard key={friend.id} name={friend.name} email={friend.email}>
                <Button
                  size="sm"
                  icon={Video}
                  onClick={() => startCall({ id: friend.id, name: friend.name }, "video")}
                  disabled={inCall}
                >
                  Video call
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={Phone}
                  onClick={() => startCall({ id: friend.id, name: friend.name }, "audio")}
                  disabled={inCall}
                >
                  Audio call
                </Button>
              </PersonCard>
            ))}
          </ul>
        )}
      </Section>

      {/* Received and sent side by side on wide screens, stacked on phones */}
      <div className="grid gap-6 md:grid-cols-2">
        <Section id="received" title="Requests received" icon={Inbox} count={received.length}>
          {received.length === 0 ? (
            <EmptyText>No pending requests</EmptyText>
          ) : (
            <ul className="flex flex-col gap-2">
              {received.map((req) => (
                <PersonCard key={req.id} name={req.sender.name}>
                  <Button
                    size="sm"
                    variant="success"
                    icon={Check}
                    onClick={() => runAction(`accept-${req.id}`, () => acceptFriendRequest(req.id))}
                    disabled={busy !== ""}
                  >
                    {busy === `accept-${req.id}` ? "Accepting..." : "Accept"}
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    icon={X}
                    onClick={() => runAction(`reject-${req.id}`, () => rejectFriendRequest(req.id))}
                    disabled={busy !== ""}
                  >
                    {busy === `reject-${req.id}` ? "Rejecting..." : "Reject"}
                  </Button>
                </PersonCard>
              ))}
            </ul>
          )}
        </Section>

        <Section id="sent" title="Requests sent" icon={Send} count={sent.length}>
          {sent.length === 0 ? (
            <EmptyText>No requests sent</EmptyText>
          ) : (
            <ul className="flex flex-col gap-2">
              {sent.map((req) => (
                <PersonCard key={req.id} name={req.receiver.name}>
                  <Badge tone="amber" icon={Clock}>
                    Pending
                  </Badge>
                </PersonCard>
              ))}
            </ul>
          )}
        </Section>
      </div>

      <Section id="find" title="Find people" icon={Search}>
        <form onSubmit={handleSearch} className="flex gap-2">
          <input
            type="search"
            aria-label="Search by name or email"
            placeholder="Search by name or email"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            className={`${inputStyles} min-w-0 flex-1`}
          />
          <Button type="submit" icon={Search} disabled={searching}>
            {searching ? "Searching..." : "Search"}
          </Button>
        </form>
        {/* Privacy (backend rule): emails are never listed, only found by an exact match */}
        <p className="-mt-2 text-xs text-muted">Search by name, or type someone&apos;s full email address.</p>
        {people.length === 0 ? (
          <EmptyText>No people found</EmptyText>
        ) : (
          <ul className="flex flex-col gap-2">
            {people.map((person) => (
              <PersonCard key={person.id} name={person.name}>
                {person.relationship === "none" ? (
                  <Button
                    size="sm"
                    icon={UserPlus}
                    onClick={() => runAction(`add-${person.id}`, () => sendFriendRequest(person.id))}
                    disabled={busy !== ""}
                  >
                    {busy === `add-${person.id}` ? "Sending..." : "Add friend"}
                  </Button>
                ) : (
                  <Badge tone={STATUS_BADGE[person.relationship].tone}>{STATUS_BADGE[person.relationship].text}</Badge>
                )}
              </PersonCard>
            ))}
          </ul>
        )}
      </Section>
    </PageShell>
  );
}
