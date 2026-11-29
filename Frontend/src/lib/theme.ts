/**
 * Light/dark theme. The user's explicit choice is stored; until they make
 * one, the OS preference is followed.
 */

const STORAGE_KEY = "theme";

export function getPreferredDark(): boolean {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "dark") return true;
    if (saved === "light") return false;
  } catch {
    // Storage unavailable — fall through to the OS preference.
  }
  return typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-color-scheme: dark)").matches
    : false;
}

export function applyTheme(dark: boolean): void {
  document.documentElement.classList.toggle("dark", dark);
}

/** Persist an explicit user choice and apply it. */
export function setTheme(dark: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, dark ? "dark" : "light");
  } catch {
    // Storage unavailable — the choice still applies for this session.
  }
  applyTheme(dark);
}
