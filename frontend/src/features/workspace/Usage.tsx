import { useQuery } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { EmptyState, ErrorState, LoadingBlock, PageHeader, Panel } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, humanize } from "@/lib/format";

interface Summary {
  plan: string | null;
  plan_name: string | null;
  period_start: string;
  meters: { meter: string; used: number; limit: number }[];
}

const LABELS: Record<string, string> = { emails: "Emails sent", enrichment_usd: "Enrichment spend (USD)", ai_tokens: "AI tokens" };

export default function Usage() {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "usage"],
    queryFn: ({ signal }) => api.get<Summary>(wsPath(ws.id, "usage"), undefined, signal),
  });
  return (
    <>
      <PageHeader title="Usage" description={query.data
        ? `${query.data.plan_name ?? "No"} plan, since ${formatDate(query.data.period_start)}.`
        : "What this workspace has used this period."} />
      <Panel flush className="max-w-3xl">
        {query.isPending ? <div className="p-5"><LoadingBlock rows={4} /></div>
          : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.meters.length === 0
            ? <EmptyState title="Nothing metered yet" description="Send a campaign or enrich leads to see usage." />
            : (
              <ul>
                {query.data.meters.map(({ meter, used, limit }) => {
                  const pct = limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
                  const label = LABELS[meter] ?? humanize(meter);
                  return (
                    <li key={meter} className="border-b border-line px-5 py-4 last:border-0">
                      <div className="flex flex-wrap justify-between gap-2">
                        <span className="font-medium">{label}</span>
                        <span className="tabular">{formatNumber(used)} <span className="text-muted">of {limit > 0 ? formatNumber(limit) : "no set limit"}</span></span>
                      </div>
                      <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={limit || used} aria-valuenow={used}
                        className="mt-2 h-2 overflow-hidden rounded-full bg-line">
                        <div className={cn("h-full", pct >= 100 ? "bg-danger" : pct >= 80 ? "bg-warning" : "bg-accent")} style={{ width: `${pct}%` }} />
                      </div>
                      {pct >= 80 && <p className="mt-1 text-[13px] text-warning">{pct >= 100 ? "Limit reached. Further use is blocked until the next period." : "Close to the limit."}</p>}
                    </li>
                  );
                })}
              </ul>
            )}
      </Panel>
    </>
  );
}
