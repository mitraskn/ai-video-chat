// Tells the user that the call is recorded (shown to BOTH people in a call).
// variant "card" for the incoming-call popup, "overlay" on the dark call stage.
import { CircleDot } from "lucide-react";

type Props = {
  variant?: "card" | "overlay";
};

export default function RecordingNotice({ variant = "card" }: Props) {
  const style =
    variant === "overlay"
      ? "rounded-full bg-black/60 px-3 py-1 text-xs text-white"
      : "rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200";
  return (
    <p data-testid="recording-notice" className={`flex items-center gap-2 ${style}`}>
      {/* a small red dot, like a "recording" light */}
      <CircleDot size={14} aria-hidden="true" className="shrink-0 text-red-500" />
      This call is recorded for an AI summary
    </p>
  );
}
