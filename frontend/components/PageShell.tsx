// The same page layout everywhere: centred column with a page title.
import { ReactNode } from "react";

type Props = {
  title: string;
  children: ReactNode;
  wide?: boolean; // wider column (e.g. the home page)
};

export default function PageShell({ title, children, wide = false }: Props) {
  return (
    <main className={`mx-auto flex w-full flex-1 flex-col gap-6 px-4 py-6 sm:py-10 ${wide ? "max-w-5xl" : "max-w-3xl"}`}>
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
      {children}
    </main>
  );
}
