import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Link, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, DataTable, ErrorState, FigureStrip, LoadingBlock, PageHeader, Panel, StatFigure,
  toast, useTableState,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber, humanize } from "@/lib/format";
import { ACTIVE, FIELD_LABELS, type Run } from "./model";
import { RunBadge } from "./RunBadge";

interface Summary extends Run {
  provider_path: { provider: string; hit: number; miss: number; cached: number; error: number; cost: number; sandbox: boolean }[];
  verified_emails: number;
  cost_per_verified_email: number | null;
  average_quality_score: number | null;
  errors: number;
}
interface Result {
  id: string;
  lead_id: string | null;
  provider: string;
  status: "hit" | "miss" | "cached" | "error";
  cost: number;
  error: string;
  data: { fields?: Record<string, unknown>; applied?: string[]; sandbox?: boolean };
  created_at: string;
}

export default function RunDetail() {
  const ws = useWorkspace();
  const { runId = "" } = useParams();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const table = useTableState({ pageSize: 50 });
  const run = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "runs", runId],
    queryFn: ({ signal }) => api.get<Summary>(wsPath(ws.id, `enrichment/runs/${runId}`), undefined, signal),
    refetchInterval: (q) => (q.state.data && !ACTIVE.includes(q.state.data.status) ? false : 2000),
  });
  const active = run.data ? ACTIVE.includes(run.data.status) : false;
  const results = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "runs", runId, "results", table.page, table.pageSize, run.data?.processed],
    queryFn: ({ signal }) => api.list<Result>(wsPath(ws.id, `enrichment/runs/${runId}/results`),
      { page: table.page, page_size: table.pageSize }, signal),
    placeholderData: keepPreviousData,
  });
  if (run.isPending) return <LoadingBlock rows={8} />;
  if (run.error) return <ErrorState error={run.error} onRetry={() => void run.refetch()} />;
  const r = run.data;
  const columns: ColumnDef<Result>[] = [
    { id: "lead", header: "Lead", enableHiding: false, cell: ({ row }) => (row.original.lead_id
      ? <Link className="text-accent hover:underline" to={`${base}/leads/${row.original.lead_id}`}>Open lead</Link> : "Deleted") },
    { id: "provider", header: "Provider", cell: ({ row }) => <span className="inline-flex items-center gap-2">
      {row.original.provider.replace(/-sandbox$/, "")}{row.original.data.sandbox && <Badge tone="warning">Sandbox</Badge>}</span> },
    { id: "status", header: "Result", cell: ({ row: { original: x } }) =>
      <Badge tone={x.status === "hit" ? "success" : x.status === "error" ? "danger" : "neutral"}>{humanize(x.status)}</Badge> },
    { id: "found", header: "Found", meta: { className: "max-w-sm" }, cell: ({ row: { original: x } }) => x.error
      || Object.entries(x.data.fields ?? {}).map(([k, v]) => `${FIELD_LABELS[k] ?? k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`).join("; ")
      || "Nothing" },
    { id: "applied", header: "Saved", cell: ({ row }) => (row.original.data.applied ?? []).map((f) => FIELD_LABELS[f] ?? f).join(", ") || "–" },
    { id: "cost", header: "Cost", meta: { align: "right" }, cell: ({ row }) => formatMoney(row.original.cost) },
    { id: "at", header: "Time", cell: ({ row }) => formatDateTime(row.original.created_at) },
  ];
  return (
    <>
      <PageHeader title="Enrichment run" back={{ to: `${base}/enrichment/runs`, label: "Runs" }}
        description={<><RunBadge status={r.status} /> Started {formatDateTime(r.created_at)}</>}
        actions={active && (
          <ConfirmDialog title="Cancel this run?" confirmLabel="Cancel run" danger
            consequence={<p>No more lookups are made. Money already spent is not refunded.</p>}
            trigger={<Button permission="enrichment.run">Cancel run</Button>}
            onConfirm={async () => {
              await api.post(wsPath(ws.id, `enrichment/runs/${r.id}/cancel`));
              toast.success("Run cancelled");
              await qc.invalidateQueries({ queryKey: ["ws", ws.id, "enrichment"] });
            }} />
        )} />
      <div aria-live="polite" className="mb-4">
        <label className="flex flex-col gap-1">
          <span>{formatNumber(r.processed)} of {formatNumber(r.total)} leads processed</span>
          <progress className="h-2 w-full accent-accent" value={r.processed} max={r.total || 1} />
        </label>
        {r.status === "queued" && <p className="text-[13px] text-muted">Waiting for the background worker.</p>}
        {r.status === "budget_stopped" && <p className="text-warning">Stopped at the budget cap. Nothing was spent above it.</p>}
      </div>
      <FigureStrip className="mb-6">
        <StatFigure label="Actual cost" value={formatMoney(r.actual_cost)} note={`Estimate ${formatMoney(r.estimated_cost)}, cap ${formatMoney(r.budget_cap)}`} />
        <StatFigure label="Verified emails" value={r.verified_emails} />
        <StatFigure label="Cost per verified email" value={r.cost_per_verified_email === null ? "–" : formatMoney(r.cost_per_verified_email)} />
        <StatFigure label="Average data quality" value={r.average_quality_score} />
        <StatFigure label="Errors" value={r.errors} />
      </FigureStrip>
      <Panel title="Provider path" description={`Asked in this order for: ${r.fields.map((f) => FIELD_LABELS[f] ?? f).join(", ")}`} flush className="mb-6">
        {r.provider_path.length === 0 ? <p className="p-5 text-muted">{active ? "No lookups yet." : "No provider was needed."}</p> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-lg text-left">
              <caption className="sr-only">Outcomes and cost by provider</caption>
              <thead><tr className="border-b border-line bg-paper text-[13px] text-muted">
                {["Provider", "Found", "Missed", "Cached", "Errors", "Cost"].map((h, i) => <th key={h} scope="col" className={`px-4 py-2 font-medium ${i ? "text-right" : ""}`}>{h}</th>)}
              </tr></thead>
              <tbody className="tabular">
                {r.provider_path.map((p) => (
                  <tr key={p.provider} className="border-b border-line last:border-0">
                    <th scope="row" className="px-4 py-2 font-medium"><span className="mr-2">{p.provider.replace(/-sandbox$/, "")}</span>{p.sandbox && <Badge tone="warning">Sandbox</Badge>}</th>
                    {[p.hit, p.miss, p.cached, p.error].map((n, i) => <td key={i} className="px-4 py-2 text-right">{formatNumber(n)}</td>)}
                    <td className="px-4 py-2 text-right">{formatMoney(p.cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
      <h2 className="mb-3 text-lg">Cost ledger</h2>
      <DataTable label="Cost ledger" columns={columns} rows={results.data?.data} meta={results.data?.meta} state={table}
        getRowId={(x) => x.id} loading={results.isPending} error={results.error} onRetry={() => void results.refetch()}
        empty={{ title: "No lookups recorded", description: active ? "Entries appear as leads are processed." : "Every value was already known.",
          action: <Button asChild><Link to={`${base}/enrichment`}>Back to the grid</Link></Button> }} />
    </>
  );
}
