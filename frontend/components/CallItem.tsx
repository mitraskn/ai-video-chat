// One call in a list. Used by Call history (full card, with the AI summary)
// and by the home page's "Recent calls" (compact row, no summary).
import { PhoneIncoming, PhoneMissed, PhoneOutgoing, Sparkles } from "lucide-react";
import Avatar from "@/components/Avatar";
import Badge from "@/components/Badge";
import SummaryText from "@/components/SummaryText";
import { CallRecord } from "@/lib/api";

const STATUS_TEXT = { completed: "Completed", rejected: "Declined", missed: "Missed" };
const STATUS_TONE = { completed: "green", rejected: "neutral", missed: "amber" } as const;

// 125 seconds → "2:05"
function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}

function Summary({ call }: { call: CallRecord }) {
  if (call.summary_status === "processing") {
    return <p className="text-sm text-muted italic">Summary in progress…</p>;
  }
  if (call.summary_status === "failed") {
    return <p className="text-sm text-red-700 dark:text-red-300">Summary could not be created</p>;
  }
  if (call.summary_status === "done") {
    return (
      <div className="rounded-xl border border-line-soft bg-subtle p-3">
        <p className="mb-1 flex items-center gap-1 text-xs font-semibold tracking-wide uppercase">
          <Sparkles size={14} aria-hidden="true" />
          <span className="rounded bg-highlight px-1 text-on-highlight">AI summary</span>
        </p>
        <SummaryText text={call.summary ?? ""} />
      </div>
    );
  }
  return null; // no recording for this call
}

type Props = {
  call: CallRecord;
  compact?: boolean; // true = short row for the home page
};

export default function CallItem({ call, compact = false }: Props) {
  // Missed calls get their own icon; otherwise the direction
  const DirectionIcon =
    call.status === "missed" ? PhoneMissed : call.direction === "outgoing" ? PhoneOutgoing : PhoneIncoming;

  const header = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex min-w-0 items-center gap-3">
        <Avatar name={call.other_user.name} />
        <div className="min-w-0">
          <p className="truncate font-medium">{call.other_user.name}</p>
          <p className="flex items-center gap-1 text-sm text-muted">
            <DirectionIcon size={14} aria-hidden="true" />
            {call.call_type === "video" ? "Video call" : "Audio call"} ·{" "}
            {call.direction === "outgoing" ? "Outgoing" : "Incoming"}
            {call.status === "completed" && ` · ${formatDuration(call.duration_seconds)}`}
          </p>
        </div>
      </div>
      <div className="flex flex-col items-end gap-1">
        <Badge tone={STATUS_TONE[call.status]}>{STATUS_TEXT[call.status]}</Badge>
        {/* The date in the user's own time zone and format */}
        <p className="text-xs text-muted">{new Date(call.started_at).toLocaleString()}</p>
      </div>
    </div>
  );

  return (
    // data-testid lets the Playwright tests find one call
    <li
      data-testid={`call-${call.id}`}
      className={
        compact
          ? "rounded-xl border border-line-soft p-3"
          : "flex flex-col gap-3 rounded-2xl border border-line bg-surface p-5 sm:p-6"
      }
    >
      {header}
      {!compact && <Summary call={call} />}
    </li>
  );
}
