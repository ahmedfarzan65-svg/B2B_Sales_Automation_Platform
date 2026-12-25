import { create } from "zustand";

/** Transient shell state only. Server records live in TanStack Query. */
export const useShell = create<{
  navOpen: boolean;
  paletteOpen: boolean;
  setNavOpen: (v: boolean) => void;
  setPaletteOpen: (v: boolean) => void;
}>((set) => ({
  navOpen: false,
  paletteOpen: false,
  setNavOpen: (navOpen) => set({ navOpen }),
  setPaletteOpen: (paletteOpen) => set({ paletteOpen }),
}));
