/** Light or dark. Follows the system until the person picks one; the pick is remembered. */
import { motionAllowed } from "./motion";

export type Theme = "light" | "dark";
const KEY = "pf:theme";

function stored(): Theme | null {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

export const currentTheme = (): Theme => stored()
  ?? (typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

export function applyTheme(theme: Theme = currentTheme()) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#090F1C" : "#13203A");
}

export function setTheme(theme: Theme, from?: { x: number; y: number }) {
  try {
    localStorage.setItem(KEY, theme);
  } catch { /* private mode: the choice lasts for this visit */ }
  const root = document.documentElement;
  if (from) {
    root.style.setProperty("--reveal-x", `${from.x}px`);
    root.style.setProperty("--reveal-y", `${from.y}px`);
  }
  if (motionAllowed() && "startViewTransition" in document) document.startViewTransition(() => applyTheme(theme));
  else applyTheme(theme);
}
