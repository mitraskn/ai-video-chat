// Green success text with an icon (e.g. "Profile saved"). Shows nothing when empty.
import { CircleCheck } from "lucide-react";

type Props = {
  message: string;
};

export default function SuccessMessage({ message }: Props) {
  if (!message) return null;
  return (
    <p className="flex items-start gap-2 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
      <CircleCheck size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
      {message}
    </p>
  );
}
