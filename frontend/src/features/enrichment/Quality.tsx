import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ErrorState, FigureStrip, LoadingBlock, PageHeader, Panel, StatFigure } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatMoney, formatNumber, humanize } from "@/lib/format";

interface Stats {
  cost_per_verified_email: number | null;
  field_coverage: Record<string, number>;
  verified: number;
  total_spend: number;
  bounce_rate: number | null;
  by_provider: { provider: string; attempts: number; hits: number; spend: number; hit_rate: number; sandbox: boolean }[];
}

export default function Quality() {
  const ws = useWorkspace();
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "stats"],
    queryFn: ({ signal }) => api.get<Stats>(wsPath(ws.id, "enrichment/stats"), undefined, signal),
  });
  if (query.isPending) return <LoadingBlock rows={8} />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const s = query.data;
  return (
    <>
      <PageHeader title="Data quality" description="How complete your lead data is and what it costs."
        actions={<Button asChild variant="primary"><Link to={`${base}/enrichment`}>Improve coverage</Link></Button>} />
      <FigureStrip className="mb-6">
        <StatFigure label="Verified emails found" value={s.verified} />
        <StatFigure label="Total enrichment spend" value={formatMoney(s.total_spend)} />
        <StatFigure label="Cost per verified email" value={s.cost_per_verified_email === null ? "–" : formatMoney(s.cost_per_verified_email)} />
        <StatFigure label="Bounce rate" value={s.bounce_rate === null ? "–" : `${formatNumber(s.bounce_rate * 100)}%`} note={s.bounce_rate === null ? "Nothing sent yet" : undefined} />
      </FigureStrip>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Panel title="Field coverage" description="Share of leads that have each field.">
          <ul className="flex flex-col gap-3">
            {Object.entries(s.field_coverage).map(([field, pct]) => (
              <li key={field} className="grid grid-cols-[9rem_1fr_3.5rem] items-center gap-3">
                <span>{humanize(field)}</span>
                <span aria-hidden className="h-2 overflow-hidden rounded-control bg-line"><span className="block h-full bg-accent" style={{ width: `${pct}%` }} /></span>
                <span className="tabular text-right font-medium">{formatNumber(pct)}%</span>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Providers" flush>
          {s.by_provider.length === 0 ? <p className="p-5 text-muted">No lookups yet. Run an enrichment to compare providers.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <caption className="sr-only">Provider performance</caption>
                <thead><tr className="border-b border-line bg-paper text-[13px] text-muted">
                  {["Provider", "Field lookups", "Hit rate", "Spend"].map((h, i) => <th key={h} scope="col" className={`px-4 py-2 font-medium ${i ? "text-right" : ""}`}>{h}</th>)}
                </tr></thead>
                <tbody className="tabular">
                  {s.by_provider.map((p) => (
                    <tr key={p.provider} className="border-b border-line last:border-0">
                      <th scope="row" className="px-4 py-2 font-medium"><span className="mr-2">{p.provider.replace(/-sandbox$/, "")}</span>{p.sandbox && <Badge tone="warning">Sandbox</Badge>}</th>
                      <td className="px-4 py-2 text-right">{formatNumber(p.attempts)}</td>
                      <td className="px-4 py-2 text-right">{formatNumber(p.hit_rate * 100)}%</td>
                      <td className="px-4 py-2 text-right">{formatMoney(p.spend)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
