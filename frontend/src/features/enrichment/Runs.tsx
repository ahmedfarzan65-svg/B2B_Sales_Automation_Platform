import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Button, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDateTime, formatMoney, formatNumber, humanize } from "@/lib/format";
import { ACTIVE, type Run } from "./model";
import { RunBadge } from "./RunBadge";

export default function Runs() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const table = useTableState({ filterKeys: ["status"] });
  const base = `/app/w/${ws.id}/enrichment`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "runs", table.params],
    queryFn: ({ signal }) => api.list<Run>(wsPath(ws.id, "enrichment/runs"), table.params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.data.some((r) => ACTIVE.includes(r.status)) ? 3000 : false),
  });
  const columns: ColumnDef<Run>[] = [
    { id: "created", header: "Started", enableHiding: false, cell: ({ row }) =>
      <Link to={`${base}/runs/${row.original.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-accent hover:underline">{formatDateTime(row.original.created_at)}</Link> },
    { id: "status", header: "Status", cell: ({ row }) => <RunBadge status={row.original.status} /> },
    { id: "progress", header: "Leads", meta: { align: "right" }, cell: ({ row }) => `${formatNumber(row.original.processed)} / ${formatNumber(row.original.total)}` },
    { id: "fields", header: "Fields", cell: ({ row }) => row.original.fields.map(humanize).join(", ") },
    { id: "est", header: "Estimate", meta: { align: "right" }, cell: ({ row }) => formatMoney(row.original.estimated_cost) },
    { id: "cost", header: "Actual cost", meta: { align: "right" }, cell: ({ row }) => formatMoney(row.original.actual_cost) },
  ];
  return (
    <>
      <PageHeader title="Enrichment runs" back={{ to: base, label: "Enrichment" }} />
      <DataTable label="Enrichment runs" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(r) => r.id} onRowClick={(r) => void navigate(`${base}/runs/${r.id}`)}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        filters={[{ key: "status", label: "Status", options: ["queued", "running", "completed", "partial", "failed", "cancelled", "budget_stopped"].map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No runs yet", description: "Select leads in the enrichment grid to start one.", action: <Button asChild variant="primary"><Link to={base}>Open enrichment</Link></Button> }} />
    </>
  );
}
