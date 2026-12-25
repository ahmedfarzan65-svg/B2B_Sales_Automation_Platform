import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge, Button, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, toast, useTableState, controlStyles } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, humanize } from "@/lib/format";

interface Alert { id: string; workspace_id: string | null; source: string; message: string; created_at: string; resolved_at: string | null }

export default function Alerts() {
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: ["status"] });
  const status = table.filters.status === "all" ? "all" : "open";
  const query = useQuery({ queryKey: ["platform", "alerts", status], queryFn: ({ signal }) => api.get<Alert[]>("/platform/alerts", { status }, signal) });
  const resolve = useMutation({
    mutationFn: (id: string) => api.post(`/platform/alerts/${id}/resolve`),
    onSuccess: () => toast.success("Alert resolved"),
    onError: (e) => toast.error("Not resolved", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["platform"] }),
  });
  return (
    <>
      <PageHeader title="Alerts" description="Operational problems raised by the platform." actions={
        <select aria-label="Show" value={status} onChange={(e) => table.set({ filters: { status: e.target.value } })} className={cn(controlStyles, "h-9 w-auto")}>
          <option value="open">Open</option><option value="all">All</option>
        </select>
      } />
      <Panel flush className="max-w-4xl">
        {query.isPending ? <div className="p-5"><LoadingBlock rows={4} /></div>
          : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.length === 0 ? <EmptyState title="No alerts" description="All clear. Check System health for queue depth." />
          : (
            <ul>
              {query.data.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3 last:border-0">
                  <div className="min-w-0 flex-1 basis-72">
                    <p className="break-words">{a.message}</p>
                    <p className="text-[13px] text-muted">{humanize(a.source)}, {formatDateTime(a.created_at)}</p>
                  </div>
                  {a.resolved_at ? <Badge tone="success">Resolved</Badge> : <Button size="sm" disabled={resolve.isPending} onClick={() => resolve.mutate(a.id)}>Resolve</Button>}
                </li>
              ))}
            </ul>
          )}
      </Panel>
    </>
  );
}
