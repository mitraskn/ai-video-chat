// A card with an icon, a title and a short text. With href it becomes a link
// (quick-action cards on the home page); without, it's plain (feature cards).
import type { LucideIcon } from "lucide-react";
import { ArrowRight } from "lucide-react";
import Link from "next/link";

type Props = {
  icon: LucideIcon;
  title: string;
  text: string;
  href?: string;
};

export default function IconCard({ icon: Icon, title, text, href }: Props) {
  const content = (
    <>
      <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-accent text-on-accent">
        <Icon size={20} aria-hidden="true" />
      </span>
      <h3 className="flex items-center gap-1 font-semibold">
        {title}
        {href && (
          <ArrowRight size={16} aria-hidden="true" className="transition-transform group-hover:translate-x-1" />
        )}
      </h3>
      <p className="text-sm text-muted">{text}</p>
    </>
  );

  const boxClass = "flex h-full flex-col gap-3 rounded-2xl border border-line bg-surface p-5";
  if (!href) return <div className={boxClass}>{content}</div>;
  return (
    // "group" lets the arrow move when the whole card is hovered
    <Link
      href={href}
      className={`${boxClass} group transition-colors hover:bg-subtle focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary`}
    >
      {content}
    </Link>
  );
}
