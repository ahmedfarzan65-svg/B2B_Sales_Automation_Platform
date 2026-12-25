import { cn } from "@/lib/cn";

/** Spam-risk score 0 (clean) to 100, as a segmented bar with the reasons in words. */
export function SpamMeter({ score, reasons = [] }: { score: number; reasons?: string[] }) {
  const band = score >= 50 ? "High" : score >= 25 ? "Medium" : "Low";
  const tone = score >= 50 ? "bg-danger" : score >= 25 ? "bg-warning" : "bg-success";
  return (
    <div>
      <p className="flex justify-between gap-3 text-[13px]">
        <span className="font-medium">Spam risk: {band.toLowerCase()}</span>
        <span className="tabular text-muted">{Math.round(score)} of 100</span>
      </p>
      <div className="mt-1.5 flex gap-0.5" aria-hidden>
        {Array.from({ length: 20 }, (_, i) => (
          <span key={i} className={cn("h-1.5 flex-1 rounded-full", i < Math.ceil(score / 5) ? tone : "bg-line")} />
        ))}
      </div>
      {reasons.length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-[13px] text-muted">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      )}
    </div>
  );
}
