// A titled card. aria-labelledby gives the section the heading as its name,
// so tests (and screen readers) can find it, e.g. the "My friends" region.
import type { LucideIcon } from "lucide-react";
import { ReactNode } from "react";
import Card from "@/components/Card";

type Props = {
  id: string; // unique per page, used for the heading id
  title: string;
  icon?: LucideIcon;
  count?: number; // optional number shown next to the title
  action?: ReactNode; // optional link/button on the right of the title
  children: ReactNode;
};

export default function Section({ id, title, icon: Icon, count, action, children }: Props) {
  return (
    <section aria-labelledby={`${id}-heading`}>
      <Card className="flex h-full flex-col gap-4">
        <div className="flex items-center justify-between gap-2">
          <h2 id={`${id}-heading`} className="flex items-center gap-2 text-lg font-semibold">
            {Icon && <Icon size={18} aria-hidden="true" className="text-muted" />}
            {title}
            {count !== undefined && (
              <span className="rounded-full bg-subtle px-2 py-0.5 text-xs font-medium text-muted">{count}</span>
            )}
          </h2>
          {action}
        </div>
        {children}
      </Card>
    </section>
  );
}
