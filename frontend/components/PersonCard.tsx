// One person in a list: avatar, name (and email, for friends) on the left, and
// whatever is passed as children (buttons or a status badge) on the right.
// Emails are only shown for friends: search results and friend requests have none.
import { ReactNode } from "react";
import Avatar from "@/components/Avatar";

type Props = {
  name: string;
  email?: string; // only for friends
  children?: ReactNode;
};

export default function PersonCard({ name, email, children }: Props) {
  return (
    // data-testid lets the Playwright tests find a card: friends by email,
    // everyone else (no email) by the generic "person" id plus their name
    <li
      data-testid={email ? `person-${email}` : "person"}
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line-soft p-3"
    >
      <div className="flex min-w-0 items-center gap-3">
        <Avatar name={name} />
        <div className="min-w-0">
          <p className="truncate font-medium">{name}</p>
          {email && <p className="truncate text-sm text-muted">{email}</p>}
        </div>
      </div>
      {/* flex-wrap above lets the buttons move under the name on narrow phones */}
      <div className="flex shrink-0 items-center gap-2">{children}</div>
    </li>
  );
}
