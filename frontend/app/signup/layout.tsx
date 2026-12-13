// Sets the browser tab title for /signup. The page itself is a client component,
// which can't export metadata, so this small server layout does it.
// The root layout's template turns it into "Sign up - AI Video & Audio Chat".
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Sign up" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
