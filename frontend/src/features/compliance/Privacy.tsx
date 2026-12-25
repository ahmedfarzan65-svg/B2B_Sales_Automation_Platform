import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, DataTable, PageHeader, Panel, SelectField, TextField, toast, useTableState } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

interface Request { id: string; contact_email: string; kind: "export" | "delete"; status: string; created_at: string; completed_at: string | null }
interface Flag { id: string; kind: string; detail: unknown; status: string; created_at: string }

function saveJson(data: unknown, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export default function Privacy() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState();
  const key = ["ws", ws.id, "privacy"];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Request>(wsPath(ws.id, "privacy/requests"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const flags = useQuery({
    queryKey: ["ws", ws.id, "abuse-flags"],
    queryFn: ({ signal }) => api.list<Flag>(wsPath(ws.id, "abuse-flags"), { page_size: 50 }, signal),
  });
  const download = async (r: Request) => {
    try {
      const detail = await api.get<{ result: unknown }>(wsPath(ws.id, `privacy/requests/${r.id}`));
      if (!detail.result) return toast.info("No file", "The export was removed by the retention policy.");
      saveJson(detail.result, `data-export-${r.id}.json`);
    } catch (e) {
      toast.error("Download failed", errorMessage(e));
    }
  };
  const columns: ColumnDef<Request>[] = [
    { id: "email", header: "Person", enableHiding: false, cell: ({ row }) => <span className="font-medium">{row.original.contact_email}</span> },
    { id: "kind", header: "Request", cell: ({ row }) => (row.original.kind === "export" ? "Export data" : "Delete data") },
    { id: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "completed" ? "success" : "neutral"}>{humanize(row.original.status)}</Badge> },
    { id: "created", header: "Received", cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "completed", header: "Completed", cell: ({ row }) => formatDateTime(row.original.completed_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" },
      cell: ({ row: { original: r } }) => r.kind === "export" && r.status === "completed"
        ? <Button size="sm" variant="ghost" onClick={() => void download(r)}>Download</Button> : null },
  ];
  return (
    <>
      <PageHeader title="Privacy requests" description={`Answer access and deletion requests. Messages are kept for ${ws.retention_days} days.`}
        actions={<NewRequest onDone={() => qc.invalidateQueries({ queryKey: key })} />} />
      <DataTable label="Privacy requests" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(r) => r.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        empty={{ title: "No requests", description: "When a person asks for their data or its deletion, record it with New request." }} />
      {flags.data && flags.data.data.length > 0 && (
        <Panel className="mt-6" title="Compliance flags" description="Raised automatically for review by the platform." flush>
          <ul className="divide-y divide-line">
            {flags.data.data.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <span className="min-w-0 flex-1 font-medium">{humanize(f.kind)}</span>
                <Badge tone={f.status === "open" ? "warning" : "neutral"}>{humanize(f.status)}</Badge>
                <span className="text-[13px] text-muted">{formatDateTime(f.created_at)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}

function NewRequest({ onDone }: { onDone: () => unknown }) {
  const ws = useWorkspace();
  const [email, setEmail] = useState("");
  const [kind, setKind] = useState<"export" | "delete">("export");
  const remove = kind === "delete";
  return (
    <ConfirmDialog title="New privacy request" danger={remove} confirmLabel={remove ? "Delete data permanently" : "Create export"}
      typeToConfirm={remove ? "DELETE" : undefined}
      consequence={
        <div className="flex flex-col gap-3">
          <TextField label="Person's email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <SelectField label="Request" value={kind} onChange={(e) => setKind(e.target.value as "export" | "delete")}
            options={[{ value: "export", label: "Export their data" }, { value: "delete", label: "Delete their data" }]} />
          {remove && <p className="text-danger">Conversations, SMS, message content and the contact record are removed, and the address is suppressed. This cannot be undone.</p>}
        </div>
      }
      trigger={<Button variant="primary" permission="compliance.manage">New request</Button>}
      onConfirm={async () => {
        if (!email.trim()) throw new Error("Enter the person's email address.");
        await api.post(wsPath(ws.id, "privacy/requests"), { email: email.trim(), kind, confirm: remove });
        toast.success(remove ? "Data deleted" : "Export ready");
        setEmail("");
        setKind("export");
        await onDone();
      }} />
  );
}
