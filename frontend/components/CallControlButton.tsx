// One round button in the call's control bar (mic, camera, end call),
// with a small caption underneath.
import type { LucideIcon } from "lucide-react";

type Props = {
  icon: LucideIcon;
  label: string; // the button's name, e.g. "Mute" / "Unmute" (changes with the state)
  caption: string; // short text under the button, e.g. "Mic"
  onClick: () => void;
  off?: boolean; // true when this mic/camera is OFF: highlighted so it's obvious
  danger?: boolean; // the red "End call" button
  disabled?: boolean;
};

export default function CallControlButton({ icon: Icon, label, caption, onClick, off, danger, disabled }: Props) {
  const colours = danger
    ? "bg-red-600 text-white hover:bg-red-700"
    : off
      ? "bg-accent text-on-accent" // yellow (light theme) / violet (dark theme)
      : "border border-line bg-surface text-ink hover:bg-subtle";

  return (
    <div className="flex flex-col items-center gap-1">
      <button
        onClick={onClick}
        disabled={disabled}
        aria-label={label}
        title={label}
        // aria-pressed tells screen readers the on/off state (not for End call)
        aria-pressed={danger ? undefined : Boolean(off)}
        className={`flex h-12 w-12 items-center justify-center rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-50 sm:h-14 sm:w-14 ${colours}`}
      >
        <Icon size={22} aria-hidden="true" />
      </button>
      {/* aria-hidden: the button already has its name (label) */}
      <span aria-hidden="true" className="text-xs text-muted">
        {caption}
      </span>
    </div>
  );
}
