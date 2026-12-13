// Yellow marker behind key words, e.g. "Video calls with <Highlight>AI summaries</Highlight>".
import { ReactNode } from "react";

export default function Highlight({ children }: { children: ReactNode }) {
  return (
    // <mark> = "highlighted text" in HTML. whitespace-nowrap keeps the key
    // words together on one line (they're short), so the marker isn't split.
    <mark data-testid="highlight" className="rounded-md bg-highlight px-1.5 whitespace-nowrap text-on-highlight">
      {children}
    </mark>
  );
}
