import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import { Skeleton } from "./States";

export function StatFigure({ label, value, note, loading, className }: {
  label: string;
  value: number | string | null | undefined;
  note?: ReactNode;
  loading?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0 px-5 py-3", className)}>
      <dt className="text-[13px] text-muted">{label}</dt>
      <dd>
        {loading
          ? <Skeleton className="mt-2 h-7 w-20" />
          : <span className="tabular block truncate font-serif text-[28px] font-semibold leading-tight">
              {typeof value === "string" ? value : formatNumber(value)}
            </span>}
        {note && <span className="block text-[13px] text-muted">{note}</span>}
      </dd>
    </div>
  );
}

/** Figures as one ruled ledger line rather than separate cards. */
export function FigureStrip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <dl className={cn("grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line sm:flex [&>*]:flex-1 [&>*]:bg-surface", className)}>
      {children}
    </dl>
  );
}
