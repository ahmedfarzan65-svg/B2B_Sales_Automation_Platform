import { Badge as AstryxBadge } from "@astryxdesign/core/Badge";
import type { ReactNode } from "react";

const variants = { neutral: "neutral", accent: "info", success: "success", warning: "warning", danger: "error" } as const;
export type Tone = keyof typeof variants;

export function Badge({ tone = "neutral", children, className }: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return <AstryxBadge variant={variants[tone]} label={children} className={className} />;
}
