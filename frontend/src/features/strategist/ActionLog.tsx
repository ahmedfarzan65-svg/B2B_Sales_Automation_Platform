import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import { Badge, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { ActionDetails, UndoButton } from "./ActionList";
import { statusTone, type Action } from "./types";

export default function ActionLog() {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["status"] });
  const query = useQuery({
    queryKey: ["ws", ws.id, "actions", table.params],
    queryFn: ({ signal }) => api.list<Action>(wsPath(ws.id, "actions"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<Action>[] = [
    { id: "tool", header: "Action", enableHiding: false, cell: ({ row }) => <span className="font-medium">{humanize(row.original.tool_name)}</span> },
    { id: "status", header: "Status", cell: ({ row }) => <Badge tone={statusTone(row.original.status)}>{humanize(row.original.status)}</Badge> },
    { id: "detail", header: "Detail", meta: { className: "whitespace-normal" }, cell: ({ row }) => <ActionDetails action={row.original} /> },
    { id: "cost", header: "Cost (USD)", meta: { align: "right" }, cell: ({ row }) => formatNumber(Number(row.original.cost)) },
    { id: "when", header: "When", cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "run", header: "Run", cell: ({ row }) => <Link className="text-accent hover:underline" to={workspaceHref(ws.id, `strategist/runs/${row.original.run_id}`)}>Open run</Link> },
    { id: "undo", header: () => <span className="sr-only">Undo</span>, enableHiding: false, meta: { align: "right" }, cell: ({ row }) => <UndoButton action={row.original} /> },
  ];
  return (
    <>
      <PageHeader title="Action log" description="Every tool the strategist used, what it returned and what can be undone." />
      <DataTable label="Actions" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(a) => a.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()} storageKey="ai-actions"
        filters={[{ key: "status", label: "Status", options: ["ok", "queued", "blocked", "failed", "flagged", "skipped"].map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "Nothing logged yet", description: "Start a run from the strategist page." }} />
    </>
  );
}
