// The one card style used on every page: theme-coloured box with a border
// (black in the light theme). Colours come from app/globals.css.
import { ReactNode } from "react";

type Props = {
  children: ReactNode;
  className?: string; // extra classes, e.g. "flex flex-col gap-4"
};

export default function Card({ children, className = "" }: Props) {
  return <div className={`rounded-2xl border border-line bg-surface p-5 sm:p-6 ${className}`}>{children}</div>;
}
