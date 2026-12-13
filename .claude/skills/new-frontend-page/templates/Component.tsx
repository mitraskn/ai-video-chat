// Example component: components/NoteCard.tsx
// One component per file, styled only with Tailwind classes.
type Props = {
  text: string;
};

export default function NoteCard({ text }: Props) {
  return <div className="rounded border p-3 shadow-sm">{text}</div>;
}
