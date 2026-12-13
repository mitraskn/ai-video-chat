// Sets the browser tab title for /profile. The page itself is a client component,
// which can't export metadata, so this small server layout does it.
// The root layout's template turns it into "Profile - AI Video & Audio Chat".
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Profile" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
