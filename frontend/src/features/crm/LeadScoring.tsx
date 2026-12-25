import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { hasRoute } from "@/app/registry";
import { useWorkspace } from "@/auth/workspace";
import { Button, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, TextField } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface Evaluation {
  leads: number;
  converted: number;
  k: number;
  enough_data: boolean;
  methods: { method: string; label: string; precision_at_k: number; lift: number | null; auc: number | null }[];
}

export default function LeadScoring() {
  const ws = useWorkspace();
  const [input, setInput] = useState("");
  const [k, setK] = useState("");
  const query = useQuery({
    queryKey: ["ws", ws.id, "lead-scoring", k],
    queryFn: ({ signal }) => api.get<Evaluation>(wsPath(ws.id, "lead-scoring"), { k }, signal),
    placeholderData: keepPreviousData,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setK(input);
  };
  const data = query.data;
  return (
    <>
      <PageHeader title="Lead scoring" description="Does the live score rank the leads that replied or closed above simpler orderings? Measured on this workspace's own outcomes." />
      {query.isPending ? <LoadingBlock rows={5} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : !data || data.leads === 0 ? (
          <EmptyState title="No leads to score yet" description="Import leads, then send to them. Replies and wins become the evidence."
            action={hasRoute("leads") && <Button asChild variant="primary"><Link to={workspaceHref(ws.id, "leads")}>Go to leads</Link></Button>} />
        ) : (
          <Panel flush title="Ranking quality" description={`${formatNumber(data.leads)} leads, ${formatNumber(data.converted)} replied or won.`}
            actions={
              <form onSubmit={submit} className="flex items-end gap-2">
                <TextField label="Top leads to judge (k)" type="number" min={1} max={1000} value={input} placeholder={String(data.k)} onChange={(e) => setInput(e.target.value)} className="w-40" />
                <Button type="submit">Apply</Button>
              </form>
            }>
            {!data.enough_data && <p role="note" className="border-b border-line bg-warning-soft px-5 py-2 text-warning">Too few outcomes to trust these figures. At least 20 leads and 3 replies or wins are needed.</p>}
            <div className="overflow-x-auto" role="region" aria-label="Ranking quality table">
              <table className="w-full text-left">
                <caption className="sr-only">Precision, lift and AUC for each ranking method</caption>
                <thead>
                  <tr className="border-b border-line text-[13px] text-muted">
                    <th scope="col" className="px-5 py-2 font-medium">Ranking</th>
                    <th scope="col" className="px-3 py-2 font-medium">Converted in top {data.k}</th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">Lift</th>
                    <th scope="col" className="px-5 py-2 text-right font-medium">AUC</th>
                  </tr>
                </thead>
                <tbody>
                  {data.methods.map((m) => (
                    <tr key={m.method} className="border-b border-line last:border-0">
                      <th scope="row" className="px-5 py-3 font-medium">{m.label}</th>
                      <td className="px-3 py-3">
                        <div className="flex items-center gap-3">
                          <div aria-hidden className="h-2 w-40 rounded-full bg-line"><div className="h-2 rounded-full bg-accent" style={{ width: `${m.precision_at_k * 100}%` }} /></div>
                          <span>{formatNumber(m.precision_at_k * 100)}%</span>
                        </div>
                      </td>
                      <td className="px-3 py-3 text-right">{m.lift == null ? "–" : `${m.lift}×`}</td>
                      <td className="px-5 py-3 text-right">{m.auc == null ? "–" : m.auc.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="border-t border-line px-5 py-3 text-[13px] text-muted">Lift compares with picking leads at random (1× is no better). AUC of 0.50 is chance; 1.00 is perfect.</p>
          </Panel>
        )}
    </>
  );
}
