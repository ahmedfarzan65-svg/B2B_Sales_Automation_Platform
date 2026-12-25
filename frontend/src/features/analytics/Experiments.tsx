import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Badge, controlStyles, ErrorState, FigureStrip, LoadingBlock, Panel, StatFigure, TextField } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatMoney } from "@/lib/format";

interface Test {
  campaign_id: string;
  campaign: string;
  node_id: string;
  leader: string;
  alpha: number;
  variants: { variant: string; sent: number; replied: number; reply_rate: number }[];
  comparisons: { variant: string; p_value: number | null; verdict: "not_enough_data" | "not_significant" | "significant" }[];
}
interface Experiments { min_per_variant: number; tests: Test[] }
export interface Costs {
  costs: { enrichment: number; ai: number; other: number; total: number };
  counts: { lead: number; reply: number; meeting: number };
  per: { lead: number | null; reply: number | null; meeting: number | null };
  notes: string[];
}

function verdictText(test: Test, c: Test["comparisons"][number], minimum: number) {
  if (c.verdict === "not_enough_data") return `Not enough data yet: each version needs ${minimum} sends.`;
  if (c.verdict === "significant") return `${test.leader} beats ${c.variant} (p = ${c.p_value}).`;
  return `No reliable difference between ${test.leader} and ${c.variant} (p = ${c.p_value}).`;
}

export function ExperimentsTab() {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "analytics", "experiments"],
    queryFn: ({ signal }) => api.get<Experiments>(wsPath(ws.id, "analytics/experiments"), undefined, signal),
  });
  if (query.isPending) return <LoadingBlock rows={4} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const data = query.data;
  if (data.tests.length === 0) {
    return <Panel title="A/B tests"><p className="text-muted">No campaign step has sent two versions yet. Add a variant to an email step, then launch the campaign.</p></Panel>;
  }
  return (
    <div className="flex flex-col gap-4">
      <p className="text-[13px] text-muted">Reply rates compared with Fisher&rsquo;s exact test at the 5% level, stricter when there are more than two versions. Checking repeatedly while a campaign is sending raises the chance of a false result.</p>
      {data.tests.map((t) => (
        <Panel key={`${t.campaign_id}-${t.node_id}`} title={t.campaign} description={`Email step ${t.node_id}`}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-sm text-left">
              <caption className="sr-only">Versions of {t.campaign}, step {t.node_id}</caption>
              <thead><tr className="border-b border-line text-[13px] text-muted">
                {["Version", "Sent", "Replied", "Reply %"].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>)}
              </tr></thead>
              <tbody>{t.variants.map((v) => (
                <tr key={v.variant} className="border-b border-line last:border-0">
                  <th scope="row" className="py-2 pr-4 font-medium">{v.variant}{v.variant === t.leader && <span className="ml-2 text-[13px] text-muted">highest</span>}</th>
                  <td className="tabular pr-4">{v.sent}</td><td className="tabular pr-4">{v.replied}</td><td className="tabular">{v.reply_rate}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <ul className="mt-3 flex flex-col gap-1">
            {t.comparisons.map((c) => (
              <li key={c.variant} className="flex flex-wrap items-center gap-2">
                <Badge tone={c.verdict === "significant" ? "success" : "neutral"}>{c.verdict === "significant" ? "Significant" : "Inconclusive"}</Badge>
                {verdictText(t, c, data.min_per_variant)}
              </li>
            ))}
          </ul>
        </Panel>
      ))}
    </div>
  );
}

export function CostsTab() {
  const ws = useWorkspace();
  const [days, setDays] = useState(30);
  const [other, setOther] = useState("");
  const otherCost = /^\d+(\.\d{1,2})?$/.test(other) ? other : "0";
  const query = useQuery({
    queryKey: ["ws", ws.id, "analytics", "costs", days, otherCost],
    queryFn: ({ signal }) => api.get<Costs>(wsPath(ws.id, "analytics/costs"), { days, other_cost: otherCost }, signal),
  });
  const money = (v: number | null) => (v === null ? "–" : formatMoney(v, "USD"));
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <select aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))} className={cn(controlStyles, "h-9 w-auto")}>
          {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
        </select>
        <TextField label="Other costs in this period (USD)" inputMode="decimal" value={other} onChange={(e) => setOther(e.target.value)} />
      </div>
      {query.isPending ? <LoadingBlock rows={3} /> : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} /> : (
        <>
          <FigureStrip>
            <StatFigure label="Cost per lead" value={money(query.data.per.lead)} note={`${query.data.counts.lead} leads added`} />
            <StatFigure label="Cost per reply" value={money(query.data.per.reply)} note={`${query.data.counts.reply} replies`} />
            <StatFigure label="Cost per meeting request" value={money(query.data.per.meeting)} note={`${query.data.counts.meeting} requests`} />
            <StatFigure label="Total cost" value={money(query.data.costs.total)} note={`Enrichment ${money(query.data.costs.enrichment)}, AI ${money(query.data.costs.ai)}`} />
          </FigureStrip>
          <ul className="list-disc pl-5 text-[13px] text-muted">{query.data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </>
      )}
    </div>
  );
}
