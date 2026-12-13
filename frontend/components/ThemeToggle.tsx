// Sun/moon button in the navbar that switches between light and dark.
"use client";

import { Moon, Sun } from "lucide-react";
import { useLayoutEffect, useSyncExternalStore } from "react";
import { applyTheme, preferredTheme, saveTheme, Theme } from "@/lib/theme";

// Re-render this button whenever data-theme on <html> changes
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

function currentTheme(): Theme {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

export default function ThemeToggle() {
  // "light" on the server (it can't know); the real value right after hydration
  const theme = useSyncExternalStore(subscribe, currentTheme, () => "light" as Theme);

  // In development, React Strict Mode resets <html> once and removes the
  // attribute the <head> script set. Put it back (does nothing in production).
  useLayoutEffect(() => {
    applyTheme(preferredTheme());
  }, []);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    saveTheme(next);
  }

  const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  return (
    <button
      onClick={toggle}
      aria-label={label}
      title={label}
      className="rounded-lg p-2 text-muted transition-colors hover:bg-subtle hover:text-ink"
    >
      {/* Both icons are in the page; the theme decides which one shows, so
          the right icon is visible from the very first paint. */}
      <Moon size={18} aria-hidden="true" className="dark:hidden" />
      <Sun size={18} aria-hidden="true" className="hidden dark:block" />
    </button>
  );
}
