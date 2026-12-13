// Red error text with an icon. Shows nothing when there is no error.
// role="alert" makes screen readers announce the message when it appears.
import { CircleAlert } from "lucide-react";

type Props = {
  message: string;
};

export default function ErrorMessage({ message }: Props) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200"
    >
      <CircleAlert size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
      {message}
    </p>
  );
}
