/** Which Astryx theme and colour mode the person uses; remembered on this device. */
import { create } from "zustand";

import { themeModes, themes, type ThemeSlug } from "@/astryx-themes";
import { motionAllowed } from "./motion";

export type Mode = "light" | "dark";
const KEY = "pf:appearance";

function initial(): { slug: ThemeSlug; mode: Mode } {
  const system: Mode = typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "{}") as { slug?: string; mode?: string };
    return {
      slug: saved.slug && saved.slug in themes ? (saved.slug as ThemeSlug) : "neutral",
      mode: saved.mode === "light" || saved.mode === "dark" ? saved.mode : system,
    };
  } catch {
    return { slug: "neutral", mode: system };
  }
}

export const useAppearance = create(initial);

/** Gothic exists only in dark, whatever the person picked for the other themes. */
export const shownMode = (slug: ThemeSlug, mode: Mode): Mode => themeModes[slug] ?? mode;

export function setAppearance(next: { slug?: ThemeSlug; mode?: Mode }, from?: { x: number; y: number }) {
  const value = { ...useAppearance.getState(), ...next };
  try {
    localStorage.setItem(KEY, JSON.stringify(value));
  } catch { /* private mode: the choice lasts for this visit */ }
  const apply = () => useAppearance.setState(value);
  const root = document.documentElement;
  if (from) {
    root.style.setProperty("--reveal-x", `${from.x}px`);
    root.style.setProperty("--reveal-y", `${from.y}px`);
  }
  if (motionAllowed() && "startViewTransition" in document) document.startViewTransition(apply);
  else apply();
}
