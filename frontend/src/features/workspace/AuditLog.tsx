import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Download } from "lucide-react";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, DataTable, Drawer, PageHeader, toast, useTableState } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

interface Event {
  id: string;
  action: string;
  actor: string;
  actor_type: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  occurred_at: string;
}

const AREAS = ["workspace", "member", "audit", "icp", "lead", "company", "contact", "enrichment", "mailbox", "campaign", "inbox", "deal", "compliance", "strategist"];

const columns: ColumnDef<Event>[] = [
  { id: "when", header: "When", enableHiding: false, cell: ({ row }) => formatDateTime(row.original.occurred_at) },
  { accessorKey: "actor", header: "Who" },
  { id: "action", header: "What happened", enableHiding: false, cell: ({ row }) => <span className="font-medium">{humanize(row.original.action)}</span> },
  { id: "target", header: "On", cell: ({ row }) => row.original.target_type || "–" },
];

export default function AuditLog() {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["action"] });
  const [open, setOpen] = useState<Event | null>(null);
  const query = useQuery({
    queryKey: ["ws", ws.id, "audit", table.params],
    queryFn: ({ signal }) => api.list<Event>(wsPath(ws.id, "audit"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const exportCsv = useMutation({
    mutationFn: () => api.download(wsPath(ws.id, "audit/export"), "audit-log.csv"),
    onError: (e) => toast.error("Export failed", errorMessage(e)),
  });
  return (
    <>
      <PageHeader title="Audit log" description="A permanent record of who changed what."
        actions={
          <Button permission="audit.export" loading={exportCsv.isPending} onClick={() => exportCsv.mutate()}>
            <Download />Export CSV
          </Button>
        } />
      <DataTable label="Audit events" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(e) => e.id} loading={query.isPending} fetching={query.isPlaceholderData} error={query.error}
        onRetry={() => void query.refetch()} onRowClick={setOpen} storageKey="audit"
        filters={[{ key: "action", label: "Area", options: AREAS.map((a) => ({ value: `${a}.`, label: humanize(a) })) }]}
        empty={{ title: "No events yet", description: "Changes to this workspace are recorded here as they happen." }} />
      <Drawer open={open !== null} onOpenChange={(v) => !v && setOpen(null)} title={open ? humanize(open.action) : "Event"}>
        {open && (
          <dl className="flex flex-col gap-3">
            {[["When", formatDateTime(open.occurred_at)], ["Who", open.actor], ["Actor type", humanize(open.actor_type)],
              ["On", `${open.target_type} ${open.target_id}`.trim() || "–"]].map(([k, v]) => (
              <div key={k}><dt className="text-muted">{k}</dt><dd className="break-all">{v}</dd></div>
            ))}
            <div>
              <dt className="text-muted">Details</dt>
              <dd><pre className="mt-1 whitespace-pre-wrap break-all rounded-control border border-line bg-paper p-3 text-xs">{JSON.stringify(open.metadata, null, 2)}</pre></dd>
            </div>
          </dl>
        )}
      </Drawer>
    </>
  );
}
