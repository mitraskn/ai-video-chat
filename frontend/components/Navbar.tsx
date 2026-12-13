// Top navigation bar shown on every page (added in app/layout.tsx).
// Logged in: Home, Friends, Calls, Profile, Log out. On phones the links
// fold into a menu. Logged out: only the app name. The theme switch is always there.
"use client"; // needs usePathname and useState

import { History, House, LogOut, Menu, User, Users, Video, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import ThemeToggle from "@/components/ThemeToggle";
import { getProfile, logout } from "@/lib/api";
import { disconnect } from "@/lib/socket";

const LINKS = [
  { href: "/", label: "Home", icon: House },
  { href: "/friends", label: "Friends", icon: Users },
  { href: "/calls", label: "Calls", icon: History },
  { href: "/profile", label: "Profile", icon: User },
];

// Pages anyone can open without logging in
const PUBLIC_PATHS = ["/", "/login", "/signup", "/forgot-password", "/reset-password"];

export default function Navbar() {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false); // phone menu
  const [homeLoggedIn, setHomeLoggedIn] = useState(false);

  // Private pages send logged-out users to /login themselves, so there we can
  // simply show the full menu. Only the Home page (open to everyone) needs to
  // ask the backend whether the user is logged in.
  useEffect(() => {
    if (pathname !== "/") return;
    getProfile()
      .then(() => setHomeLoggedIn(true))
      .catch(() => setHomeLoggedIn(false));
  }, [pathname]);

  const loggedIn = PUBLIC_PATHS.includes(pathname) ? pathname === "/" && homeLoggedIn : true;

  async function handleLogout() {
    setMenuOpen(false);
    try {
      await logout();
    } catch {
      // Even if the request failed, leave the private pages
    }
    disconnect(); // close the call WebSocket: it was opened with the old login
    // A FULL page load, not router.push: cacheComponents (next.config.ts) keeps
    // visited pages in memory with this user's data (profile, friends, calls).
    // Loading fresh throws all of it away, so the next user can't see any of it.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload on purpose (see above)
    window.location.assign("/login");
  }

  // The page we're on is highlighted (aria-current also tells screen readers)
  function linkClass(href: string, mobile: boolean) {
    const active = pathname === href;
    const base = mobile ? "flex w-full px-3 py-2 text-base" : "inline-flex px-3 py-2 text-sm";
    return `${base} items-center gap-2 rounded-lg font-medium transition-colors ${
      active ? "bg-accent text-on-accent" : "text-muted hover:bg-subtle hover:text-ink"
    }`;
  }

  const logoutClass =
    "items-center gap-2 rounded-lg font-medium text-red-700 transition-colors hover:bg-subtle dark:text-red-300";

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface/90 backdrop-blur">
      <nav aria-label="Main" className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-2 px-4">
        <Link href="/" className="flex items-center gap-2 font-bold">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary text-on-primary">
            <Video size={16} aria-hidden="true" />
          </span>
          AI Video & Audio Chat
        </Link>

        <div className="flex items-center gap-1">
          {/* Wide screens: links in a row ("hidden sm:flex" = hidden on phones) */}
          {loggedIn && (
            <div className="hidden items-center gap-1 sm:flex">
              {LINKS.map(({ href, label, icon: Icon }) => (
                <Link
                  key={href}
                  href={href}
                  aria-current={pathname === href ? "page" : undefined}
                  className={linkClass(href, false)}
                >
                  <Icon size={16} aria-hidden="true" />
                  {label}
                </Link>
              ))}
              <button onClick={handleLogout} className={`inline-flex px-3 py-2 text-sm ${logoutClass}`}>
                <LogOut size={16} aria-hidden="true" />
                Log out
              </button>
            </div>
          )}

          <ThemeToggle />

          {/* Phones: menu button ("sm:hidden" = hidden on wide screens) */}
          {loggedIn && (
            <button
              onClick={() => setMenuOpen(!menuOpen)}
              aria-expanded={menuOpen}
              aria-label="Menu"
              className="rounded-lg p-2 text-muted hover:bg-subtle hover:text-ink sm:hidden"
            >
              {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
            </button>
          )}
        </div>
      </nav>

      {/* The phone menu. Only rendered while open, so its links never
          appear twice on the page. */}
      {loggedIn && menuOpen && (
        <div className="border-t border-line px-4 py-2 sm:hidden">
          {LINKS.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              onClick={() => setMenuOpen(false)}
              aria-current={pathname === href ? "page" : undefined}
              className={linkClass(href, true)}
            >
              <Icon size={18} aria-hidden="true" />
              {label}
            </Link>
          ))}
          <button onClick={handleLogout} className={`flex w-full px-3 py-2 text-left text-base ${logoutClass}`}>
            <LogOut size={18} aria-hidden="true" />
            Log out
          </button>
        </div>
      )}
    </header>
  );
}
