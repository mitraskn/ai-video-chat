// Small rounded label, e.g. "Verified" or "Pending", with an optional icon.
import type { LucideIcon } from "lucide-react";
import { ReactNode } from "react";

type Tone = "green" | "amber" | "red" | "accent" | "neutral";

const TONES: Record<Tone, string> = {
  green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  amber: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300",
  red: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300",
  accent: "bg-accent text-on-accent", // yellow (light) / violet (dark)
  neutral: "bg-subtle text-muted",
};

type Props = {
  tone?: Tone;
  icon?: LucideIcon;
  children: ReactNode;
};

export default function Badge({ tone = "neutral", icon: Icon, children }: Props) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {Icon && <Icon size={12} aria-hidden="true" />}
      {children}
    </span>
  );
}
