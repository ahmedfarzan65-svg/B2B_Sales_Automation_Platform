/** Signature element: the sales motion as one continuous ribbon with live counts. */
import { LazyMotion, domAnimation, m, useReducedMotion } from "motion/react";
import { Link } from "react-router";

import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import { CountUp } from "./CountUp";

export interface RibbonStage {
  key: string;
  label: string;
  count: number | null | undefined;
  loading?: boolean;
  to?: string;
}

const NOTCH = 14;
const shape = (first: boolean, last: boolean) =>
  `polygon(0 0, calc(100% - ${last ? 0 : NOTCH}px) 0, 100% 50%, calc(100% - ${last ? 0 : NOTCH}px) 100%, 0 100%, ${first ? 0 : NOTCH}px 50%)`;

export function PipelineRibbon({ stages, animate = false, className }: {
  stages: RibbonStage[];
  /** Draw once on load (overview only). */
  animate?: boolean;
  className?: string;
}) {
  const reduced = useReducedMotion();
  return (
    <LazyMotion features={domAnimation} strict>
      <m.ol
        aria-label="Sales pipeline"
        className={cn("grid grid-cols-2 gap-px sm:grid-cols-3 sm:gap-y-1 lg:flex lg:gap-0", className)}
        initial={animate && !reduced ? { clipPath: "inset(0 100% 0 0)" } : false}
        animate={{ clipPath: "inset(0 0% 0 0)" }}
        transition={{ duration: 0.7, ease: [0.3, 0.6, 0.2, 1] }}
      >
        {stages.map((s, i) => {
          const first = i === 0;
          const body = (
            <>
              <span className="tabular block font-serif text-2xl font-semibold leading-tight">
                {s.loading ? <span className="text-navy-muted" aria-label="Loading">…</span>
                  : typeof s.count === "number" ? <CountUp value={s.count} /> : formatNumber(s.count)}
              </span>
              <span className="block truncate text-[13px] text-navy-muted">{s.label}</span>
            </>
          );
          const inner = cn("on-navy block h-full py-3 pr-5 text-white", first ? "pl-5" : "pl-5 lg:pl-7");
          return (
            <li key={s.key}
              // Deepening navy to teal reads as progress through the funnel.
              style={{
                backgroundColor: `color-mix(in srgb, var(--color-on-light), var(--color-data-categorical-blue) ${(i / Math.max(stages.length - 1, 1)) * 100}%)`,
                ["--shape" as string]: shape(first, i === stages.length - 1),
              }}
              className={cn("min-w-0 lg:flex-1 lg:[clip-path:var(--shape)]", !first && "lg:-ml-2.5")}
            >
              {s.to
                ? <Link to={s.to} className={cn(inner, "transition-colors hover:bg-white/10 focus-visible:-outline-offset-4")}>{body}</Link>
                : <div className={inner}>{body}</div>}
            </li>
          );
        })}
      </m.ol>
    </LazyMotion>
  );
}
