import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

const twMerge = extendTailwindMerge({
  extend: { classGroups: { rounded: [{ rounded: ["control", "panel"] }] } },
});

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));
