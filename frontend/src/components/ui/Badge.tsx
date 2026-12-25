import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

const tones = {
  neutral: "border-line-strong bg-paper text-ink",
  accent: "border-accent/30 bg-accent-soft text-accent-strong",
  success: "border-success/30 bg-success-soft text-success",
  warning: "border-warning/30 bg-warning-soft text-warning",
  danger: "border-danger/30 bg-danger-soft text-danger",
} as const;
export type Tone = keyof typeof tones;

export function Badge({ tone = "neutral", children, className }: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-control border px-1.5 py-px text-xs font-medium [&_svg]:size-3", tones[tone], className)}>
      {children}
    </span>
  );
}
