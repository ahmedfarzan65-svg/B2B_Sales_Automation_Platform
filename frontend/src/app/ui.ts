import { create } from "zustand";

/** Transient shell state only. Server records live in TanStack Query. */
export const useShell = create<{
  navOpen: boolean;
  setNavOpen: (v: boolean) => void;
  paletteOpen: boolean;
  setPaletteOpen: (v: boolean) => void;
}>((set) => ({
  navOpen: false,
  setNavOpen: (navOpen) => set({ navOpen }),
  paletteOpen: false,
  setPaletteOpen: (paletteOpen) => set({ paletteOpen }),
}));
