// Call page: app/call/page.tsx → /call
// The call itself lives in CallProvider (so it survives page changes);
// this page only shows it and has the buttons.
"use client";

import { History, Mic, MicOff, PhoneOff, Users, Video, VideoOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import Button, { buttonStyles } from "@/components/Button";
import CallControlButton from "@/components/CallControlButton";
import { useCall } from "@/components/CallProvider";
import CallTimer from "@/components/CallTimer";
import Card from "@/components/Card";
import ErrorMessage from "@/components/ErrorMessage";
import RecordingNotice from "@/components/RecordingNotice";
import VideoTile from "@/components/VideoTile";
import { getProfile } from "@/lib/api";

export default function CallPage() {
  const router = useRouter();
  const {
    call,
    uploadStatus,
    localStream,
    remoteStream,
    muted,
    cameraOff,
    remoteMuted,
    remoteCameraOff,
    connectedAt,
    hangUp,
    toggleMute,
    toggleCamera,
    dismiss,
  } = useCall();

  // My own name, for the letter on my avatar ("You" until it has loaded)
  const [myName, setMyName] = useState("You");
  useEffect(() => {
    getProfile()
      .then((profile) => setMyName(profile.name))
      .catch(() => {}); // not important: the avatar just shows "Y"
  }, []);

  if (call.phase === "idle" || call.phase === "incoming") {
    return (
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <Card className="flex w-full max-w-sm flex-col items-center gap-4 text-center">
          <p>No call in progress</p>
          <Link href="/friends" className={buttonStyles("primary")}>
            Back to friends
          </Link>
        </Card>
      </main>
    );
  }

  if (call.phase === "ended") {
    return (
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <Card className="flex w-full max-w-sm flex-col items-center gap-4 text-center">
          {/* "<name> declined the call", "<name> is offline", "No answer", "Call ended" */}
          <p className="text-lg font-semibold" data-testid="call-message">
            {call.message}
          </p>
          {/* The caller's browser uploads the recording for the AI summary */}
          {uploadStatus === "uploading" && <p className="text-sm">Uploading recording…</p>}
          {uploadStatus === "uploaded" && (
            <p className="text-sm text-emerald-800 dark:text-emerald-300">
              Recording uploaded. The summary will appear in Call history.
            </p>
          )}
          {uploadStatus === "failed" && <ErrorMessage message="The recording could not be uploaded" />}
          <div className="flex flex-wrap justify-center gap-3">
            <Button
              icon={Users}
              onClick={() => {
                dismiss();
                router.push("/friends");
              }}
            >
              Back to friends
            </Button>
            <Link href="/calls" onClick={dismiss} className={buttonStyles("secondary")}>
              <History size={16} aria-hidden="true" />
              Call history
            </Link>
          </div>
        </Card>
      </main>
    );
  }

  // outgoing (ringing) or active
  const isVideo = call.callType === "video";
  const ringing = call.phase === "outgoing";
  const peerName = call.peer.name;

  return (
    // Fills the screen below the navbar (3.5rem + its 1px border); the stage
    // takes all the space the control bar doesn't need
    <main className="mx-auto flex h-[calc(100dvh-3.5rem-1px)] w-full max-w-5xl flex-col gap-3 p-3 sm:gap-4 sm:p-4">
      {/* The stage: dark in both themes, white text */}
      <div data-testid="call-stage" className="relative min-h-0 flex-1 overflow-hidden rounded-3xl bg-stage text-white">
        {isVideo ? (
          <>
            {/* The friend, big. Avatar instead when their camera is off (or not connected yet) */}
            <VideoTile
              variant="main"
              stream={remoteStream}
              name={peerName}
              showVideo={remoteStream !== null && !remoteCameraOff}
              testId="remote-video"
            />
            {/* Me, small in the corner */}
            <VideoTile
              variant="pip"
              stream={localStream}
              name="You"
              avatarName={myName}
              showVideo={localStream !== null && !cameraOff}
              micOff={muted}
              muted
              testId="local-video"
            />
          </>
        ) : (
          // Audio-only: both avatars, no pictures
          <div className="flex h-full flex-wrap items-center justify-center gap-10 px-6 pt-24 pb-6 sm:gap-24">
            <VideoTile
              variant="audio"
              stream={remoteStream}
              name={peerName}
              showVideo={false}
              micOff={remoteMuted}
              testId="remote-video"
            />
            <VideoTile
              variant="audio"
              stream={localStream}
              name="You"
              avatarName={myName}
              showVideo={false}
              micOff={muted}
              muted
              testId="local-video"
            />
          </div>
        )}

        {/* Top bar: friend's name and the timer, over the video */}
        <div className="absolute inset-x-0 top-0 z-20 flex flex-wrap items-start justify-between gap-2 bg-linear-to-b from-black/70 to-transparent p-4">
          <div>
            <h1 className="flex items-center gap-2 text-lg font-semibold sm:text-xl" data-testid="call-peer-name">
              {peerName}
              {remoteMuted && (
                <span data-testid="remote-muted" title={`${peerName} is muted`}>
                  <MicOff size={18} aria-label={`${peerName} is muted`} />
                </span>
              )}
            </h1>
            <p className="text-sm text-white/80" data-testid="call-status">
              {ringing ? "Calling…" : connectedAt ? <CallTimer since={connectedAt} /> : "Connecting…"}
            </p>
          </div>
          <RecordingNotice variant="overlay" />
        </div>
      </div>

      {/* Control bar */}
      <div
        role="toolbar"
        aria-label="Call controls"
        className="flex items-start justify-center gap-6 rounded-2xl border border-line bg-surface px-4 py-3 sm:gap-10"
      >
        <CallControlButton
          icon={muted ? MicOff : Mic}
          label={muted ? "Unmute" : "Mute"}
          caption={muted ? "Muted" : "Mic"}
          off={muted}
          onClick={toggleMute}
          disabled={!localStream}
        />
        {isVideo && (
          <CallControlButton
            icon={cameraOff ? VideoOff : Video}
            label={cameraOff ? "Camera on" : "Camera off"}
            caption={cameraOff ? "Camera off" : "Camera"}
            off={cameraOff}
            onClick={toggleCamera}
            disabled={!localStream}
          />
        )}
        <CallControlButton icon={PhoneOff} label="End call" caption="End" danger onClick={hangUp} />
      </div>
    </main>
  );
}
