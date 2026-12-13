// "<name> is calling…" box with Accept / Reject. Shown on top of any page.
import { Phone, PhoneOff } from "lucide-react";
import Avatar from "@/components/Avatar";
import Button from "@/components/Button";
import RecordingNotice from "@/components/RecordingNotice";
import type { CallType } from "@/lib/socket";

type Props = {
  name: string;
  callType: CallType;
  onAccept: () => void;
  onReject: () => void;
};

export default function IncomingCallPopup({ name, callType, onAccept, onReject }: Props) {
  return (
    <div
      role="dialog"
      aria-label="Incoming call"
      className="fixed right-4 bottom-4 left-4 z-50 flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-xl sm:left-auto sm:w-80"
    >
      <div className="flex items-center gap-3">
        <Avatar name={name} />
        <div>
          <p className="font-semibold">{name} is calling…</p>
          <p className="text-sm text-muted">{callType === "video" ? "Video call" : "Audio call"}</p>
        </div>
      </div>
      {/* Told BEFORE accepting, so the callee can decide */}
      <RecordingNotice />
      <div className="flex gap-2">
        <Button variant="success" icon={Phone} onClick={onAccept} className="flex-1">
          Accept
        </Button>
        <Button variant="danger" icon={PhoneOff} onClick={onReject} className="flex-1">
          Reject
        </Button>
      </div>
    </div>
  );
}
