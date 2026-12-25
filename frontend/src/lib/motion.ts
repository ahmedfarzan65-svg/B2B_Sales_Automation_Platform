/** False in tests and for people who asked their system for less motion. */
export const motionAllowed = () =>
  typeof window !== "undefined" && typeof window.matchMedia === "function"
  && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
