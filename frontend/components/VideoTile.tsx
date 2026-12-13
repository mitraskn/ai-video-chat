// One person in a call.
//   variant "main":  the friend, filling the whole stage
//   variant "pip":   me, small in the corner ("picture in picture")
//   variant "audio": audio-only calls, avatar and name (no picture)
// When there's no picture (camera off, audio call, still connecting) the
// avatar is shown ON TOP of the <video>. The <video> stays in the page, so
// the friend's sound keeps playing.
"use client";

import { MicOff } from "lucide-react";
import { useEffect, useRef } from "react";
import Avatar from "@/components/Avatar";

type Props = {
  stream: MediaStream | null;
  name: string; // shown as text, e.g. the friend's name or "You"
  avatarName?: string; // whose first letter the avatar shows (default: name)
  showVideo: boolean;
  variant: "main" | "pip" | "audio";
  micOff?: boolean; // show a "muted" icon
  muted?: boolean; // true for MY tile, so I don't hear myself (echo)
  testId: string;
};

export default function VideoTile({
  stream,
  name,
  avatarName = name,
  showVideo,
  variant,
  micOff = false,
  muted = false,
  testId,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);

  // A MediaStream can't be set as an HTML attribute; it must be set on the element
  useEffect(() => {
    if (videoRef.current) videoRef.current.srcObject = stream;
  }, [stream]);

  const box = {
    main: "absolute inset-0",
    // small and portrait on phones, wider on bigger screens
    pip: "absolute right-3 bottom-3 z-10 aspect-[3/4] w-24 overflow-hidden rounded-xl border-2 border-white/30 shadow-lg sm:aspect-video sm:w-48",
    audio: "relative flex flex-col items-center gap-3",
  }[variant];

  const mutedIcon = micOff && (
    <span
      data-testid={`${testId}-muted`}
      title={`${name} is muted`}
      className="inline-flex items-center rounded-full bg-black/60 p-1.5 text-white"
    >
      <MicOff size={variant === "pip" ? 12 : 16} aria-label={`${name} is muted`} />
    </span>
  );

  if (variant === "audio") {
    return (
      <div className={box} data-testid={`${testId}-avatar`}>
        {/* Hidden, but still plays the friend's voice */}
        <video ref={videoRef} data-testid={testId} autoPlay playsInline muted={muted} className="hidden" />
        <Avatar name={avatarName} size="xl" />
        <p className="flex items-center gap-2 text-lg font-semibold">
          {name}
          {mutedIcon}
        </p>
      </div>
    );
  }

  return (
    <div className={`${box} bg-stage`}>
      <video
        ref={videoRef}
        data-testid={testId}
        autoPlay
        playsInline // iPhone: play inside the page, not full screen
        muted={muted}
        // My own picture is mirrored, like a mirror (what people expect)
        className={`h-full w-full object-cover ${variant === "pip" ? "-scale-x-100" : ""}`}
      />
      {!showVideo && (
        <div
          data-testid={`${testId}-avatar`}
          className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-stage"
        >
          <Avatar name={avatarName} size={variant === "pip" ? "sm" : "xl"} />
          {variant === "main" && <p className="text-lg font-semibold">{name}</p>}
        </div>
      )}
      {variant === "pip" && (
        <span className="absolute bottom-1.5 left-1.5 flex items-center gap-1 rounded bg-black/60 px-1.5 py-0.5 text-xs">
          {name}
          {mutedIcon}
        </span>
      )}
    </div>
  );
}
