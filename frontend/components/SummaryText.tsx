// The text of an AI call summary.
// New summaries are "- " bullet points (one per line) → shown as a styled list.
// Anything else (older summaries, "No speech was detected in this call.") → a paragraph.

// "- Meet on Friday\n- Finish the report" → ["Meet on Friday", "Finish the report"],
// or null when not every line is a bullet
function bulletPoints(text: string): string[] | null {
  const lines = text
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line !== "");
  if (lines.length === 0 || !lines.every((line) => line.startsWith("- "))) return null;
  return lines.map((line) => line.slice(2).trim());
}

export default function SummaryText({ text }: { text: string }) {
  const points = bulletPoints(text);

  if (!points) {
    // whitespace-pre-line keeps any line breaks
    return (
      <p data-testid="call-summary" className="text-sm whitespace-pre-line">
        {text}
      </p>
    );
  }

  return (
    // role="list": some browsers drop the list meaning when the bullets are custom
    <ul data-testid="call-summary" role="list" className="flex flex-col gap-1.5 text-sm">
      {points.map((point, index) => (
        <li key={index} className="flex gap-2.5">
          {/* our own bullet: a small yellow dot (the highlight colour, both themes) */}
          <span
            aria-hidden="true"
            data-testid="summary-bullet"
            className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-highlight ring-1 ring-line"
          />
          <span>{point}</span>
        </li>
      ))}
    </ul>
  );
}
