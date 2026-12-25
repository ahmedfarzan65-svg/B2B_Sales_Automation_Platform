import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";

import { Button, DataTable, PageHeader, toast, useTableState } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

interface Job { id: string; kind: string; name: string; error: string; attempts: number; failed_at: string | null; workspace_id: string; workspace_name: string }

export default function Jobs() {
  const qc = useQueryClient();
  const table = useTableState();
  const query = useQuery({ queryKey: ["platform", "jobs"], queryFn: ({ signal }) => api.get<Job[]>("/platform/failed-jobs", undefined, signal) });
  const retry = useMutation({
    mutationFn: (j: Job) => api.post(`/platform/failed-jobs/${j.id}/retry`, { kind: j.kind, workspace_id: j.workspace_id }),
    onSuccess: () => toast.success("Queued again"),
    onError: (e) => toast.error("Not queued", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["platform"] }),
  });
  const columns: ColumnDef<Job>[] = [
    { id: "name", header: "Job", enableHiding: false, cell: ({ row }) => <span className="font-medium">{row.original.name}</span> },
    { id: "kind", header: "Kind", cell: ({ row }) => humanize(row.original.kind) },
    { id: "workspace", header: "Workspace", cell: ({ row }) => row.original.workspace_name },
    { id: "error", header: "Error", cell: ({ row }) => <span title={row.original.error}>{row.original.error}</span> },
    { id: "attempts", header: "Attempts", meta: { align: "right" }, cell: ({ row }) => row.original.attempts },
    { id: "failed", header: "Failed", cell: ({ row }) => formatDateTime(row.original.failed_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" }, cell: ({ row }) => (
      <Button size="sm" disabled={retry.isPending} onClick={() => retry.mutate(row.original)} aria-label={`Retry ${row.original.name}`}>Retry</Button>
    ) },
  ];
  return (
    <>
      <PageHeader title="Failed jobs" description="Events, webhook deliveries and strategist runs that gave up." />
      <DataTable label="Failed jobs" columns={columns} rows={query.data} state={table} getRowId={(j) => j.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        empty={{ title: "Nothing has failed", description: "Failed work appears here with a retry button. Check System health for queue depth." }} />
    </>
  );
}
