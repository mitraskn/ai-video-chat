import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import CallProvider from "@/components/CallProvider";
import Navbar from "@/components/Navbar";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  // Each page sets its own title (in its folder's layout.tsx); %s is replaced by it,
  // e.g. "Friends - AI Video & Audio Chat". "default" is used when a page sets none.
  title: { default: "AI Video & Audio Chat", template: "%s - AI Video & Audio Chat" },
  description: "Video calls with friends and AI call summaries",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // data-theme="light" is the server's guess; the <head> script corrects it
    // before the page is drawn. suppressHydrationWarning: React must accept
    // the attribute the script changed instead of complaining about it.
    <html
      lang="en"
      data-theme="light"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        {/* Picks the theme before anything is drawn (no flash). See lib/theme.ts */}
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="flex min-h-full flex-col bg-page font-sans text-ink">
        {/* Wraps every page: keeps the call WebSocket and shows incoming calls anywhere */}
        <CallProvider>
          <Navbar />
          {children}
        </CallProvider>
      </body>
    </html>
  );
}
