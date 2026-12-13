// Call length, counting up every second: "0:42", "12:05", "1:02:09".
"use client";

import { useEffect, useState } from "react";

// 3729 seconds → "1:02:09"; 65 → "1:05"
function formatElapsed(totalSeconds: number): string {
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = String(totalSeconds % 60).padStart(2, "0");
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, "0")}:${seconds}` : `${minutes}:${seconds}`;
}

type Props = {
  since: number; // when the call was answered (Date.now())
};

export default function CallTimer({ since }: Props) {
  const [now, setNow] = useState(() => Date.now());

  // Re-render once per second (stopped when the timer disappears)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const elapsed = Math.max(0, Math.floor((now - since) / 1000));
  return (
    // tabular-nums: all digits the same width, so the timer doesn't wobble
    <span data-testid="call-timer" className="tabular-nums">
      {formatElapsed(elapsed)}
    </span>
  );
}
