import { cn } from "@/lib/cn";

export const healthTone = (score: number, minimum: number) =>
  score < minimum ? "danger" : score < minimum + 20 ? "warning" : "success";

/** A 270 degree dial. The tick marks the pause threshold; the number and label carry the meaning. */
export function HealthGauge({ score, minimum = 60, size = 112 }: { score: number; minimum?: number; size?: number }) {
  const r = 44;
  const c = 2 * Math.PI * r;
  const arc = c * 0.75;
  const tone = healthTone(score, minimum);
  const angle = ((135 + 270 * (Math.min(100, Math.max(0, minimum)) / 100)) * Math.PI) / 180;
  const point = (radius: number) => [50 + radius * Math.cos(angle), 50 + radius * Math.sin(angle)] as const;
  const [x1, y1] = point(37);
  const [x2, y2] = point(50);
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} role="img"
      aria-label={`Health score ${Math.round(score)} out of 100. Pause threshold ${Math.round(minimum)}.`}>
      <circle cx="50" cy="50" r={r} fill="none" strokeWidth="8" strokeLinecap="round" className="stroke-line"
        strokeDasharray={`${arc} ${c}`} transform="rotate(135 50 50)" />
      {score > 0 && (
        <circle cx="50" cy="50" r={r} fill="none" strokeWidth="8" strokeLinecap="round"
          className={cn("transition-[stroke-dasharray] duration-200", tone === "danger" ? "stroke-danger" : tone === "warning" ? "stroke-warning" : "stroke-success")}
          strokeDasharray={`${(arc * score) / 100} ${c}`} transform="rotate(135 50 50)" />
      )}
      <line x1={x1} y1={y1} x2={x2} y2={y2} className="stroke-ink" strokeWidth="1.5" />
      <text x="50" y="55" textAnchor="middle" className="fill-ink font-serif text-[26px] font-semibold">{Math.round(score)}</text>
    </svg>
  );
}

/** A rate against its limit: the bar turns red past the line. */
export function RateBar({ label, rate, limit }: { label: string; rate: number; limit: number }) {
  const max = Math.max(limit * 2, rate, 0.0001);
  const over = rate >= limit;
  const percent = (v: number) => `${(v * 100).toFixed(v < 0.01 ? 2 : 1)}%`;
  return (
    <div>
      <p className="flex justify-between gap-3 text-[13px]">
        <span>{label}</span>
        <span className={cn("tabular font-medium", over && "text-danger")}>{percent(rate)} <span className="font-normal text-muted">limit {percent(limit)}</span></span>
      </p>
      <div className="relative mt-1 h-2 rounded-full bg-line" aria-hidden>
        <div className={cn("h-2 rounded-full", over ? "bg-danger" : "bg-accent")} style={{ width: `${(rate / max) * 100}%` }} />
        <span className="absolute -top-0.5 h-3 w-0.5 bg-ink" style={{ left: `${(limit / max) * 100}%` }} />
      </div>
    </div>
  );
}
