// Light / dark theme helpers. The theme is the data-theme attribute on <html>;
// app/globals.css gives each theme its colours.

export type Theme = "light" | "dark";

export const THEME_KEY = "theme"; // localStorage key

// Runs in <head> (see app/layout.tsx) BEFORE the page is drawn, so there is
// never a flash of the wrong theme. Saved choice first, else the system setting.
// try/catch: localStorage can be blocked (e.g. some private windows).
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${THEME_KEY}");if(t!=="light"&&t!=="dark"){t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}document.documentElement.setAttribute("data-theme",t)}catch(e){}})()`;

// The same choice as THEME_SCRIPT, for use in React code (browser only)
export function preferredTheme(): Theme {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // localStorage blocked: fall through to the system setting
  }
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(theme: Theme) {
  document.documentElement.setAttribute("data-theme", theme);
}

export function saveTheme(theme: Theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Can't save: the theme still changes for this visit
  }
}
