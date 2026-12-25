/** The sign-in picture: leads travelling the pipeline, fewer at each stage, the way a funnel behaves. */
import { useEffect, useState } from "react";

import { cn } from "@/lib/cn";
import { motionAllowed } from "@/lib/motion";

const STAGES = [
  ["ICP", "Describe who you sell to"],
  ["Leads", "Build a list that fits"],
  ["Verified", "Check every address"],
  ["Contacted", "Send within your limits"],
  ["Replied", "Sort what comes back"],
  ["Deals", "Move them to close"],
] as const;

const GAP = 56;
const x = (i: number) => (i % 2 ? 54 : 18);
const y = (i: number) => 22 + i * GAP;
const path = STAGES.map((_, i) => (i === 0 ? `M${x(0)} ${y(0)}` : `C${x(i - 1)} ${y(i - 1) + 30} ${x(i)} ${y(i) - 30} ${x(i)} ${y(i)}`)).join(" ");

/** One travelling lead: how far down the path it gets before it drops out (0 to 1). */
const DOTS = [1, 0.8, 0.6, 1, 0.4, 0.8, 0.2, 0.6, 1].map((reach, i) => ({ reach, delay: i * 0.75 }));

export function FlowScene() {
  const animate = motionAllowed();
  const [active, setActive] = useState(animate ? 0 : STAGES.length - 1);

  useEffect(() => {
    if (!animate) return;
    const timer = setInterval(() => setActive((i) => (i + 1) % STAGES.length), 1400);
    return () => clearInterval(timer);
  }, [animate]);

  return (
    <div className="relative max-w-sm" style={{ height: STAGES.length * GAP - 12 }}>
      <svg aria-hidden width="72" height={STAGES.length * GAP} className="absolute left-0 top-0 overflow-visible">
        <path d={path} fill="none" stroke="#2B3A58" strokeWidth="2" />
        {animate && DOTS.map((dot, i) => (
          <circle key={i} r="3.5" fill={dot.reach === 1 ? "#7FD6DA" : "#3E9AA0"} opacity="0">
            <animateMotion path={path} dur={`${2 + dot.reach * 5}s`} begin={`${dot.delay}s`} repeatCount="indefinite"
              calcMode="linear" keyPoints={`0;${dot.reach}`} keyTimes="0;1" />
            <animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.08;0.88;1" dur={`${2 + dot.reach * 5}s`}
              begin={`${dot.delay}s`} repeatCount="indefinite" />
          </circle>
        ))}
        {STAGES.map(([name], i) => (
          <circle key={name} cx={x(i)} cy={y(i)} r={i === active ? 9 : 6} fill={i <= active ? "#3E9AA0" : "#1F2F4F"}
            stroke={i === active ? "#FFFFFF" : "#3E9AA0"} strokeWidth="2" style={{ transition: "r 300ms, fill 300ms" }} />
        ))}
      </svg>
      <ol className="stagger">
        {STAGES.map(([name, what], i) => (
          <li key={name} className={cn("absolute left-24 transition-transform duration-300", i === active && "translate-x-1.5")}
            style={{ top: y(i) - 20 }}>
            <strong className="block font-semibold">{name}</strong>
            <span className={cn("transition-colors duration-300", i === active ? "text-white" : "text-navy-muted")}>{what}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
