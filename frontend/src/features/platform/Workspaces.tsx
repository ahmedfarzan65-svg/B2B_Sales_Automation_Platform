import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";

import {
  Badge, Button, ConfirmDialog, DataTable, Drawer, PageHeader, TextField, toast, useTableState,
} from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate, formatNumber, humanize } from "@/lib/format";
import { useAdminReason, type WorkspaceRow } from "./shared";

export default function Workspaces() {
  const table = useTableState({ filterKeys: ["status"] });
  const [openId, setOpenId] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ["platform", "workspaces", table.params],
    queryFn: ({ signal }) => api.list<WorkspaceRow>("/platform/workspaces", table.params, signal),
    placeholderData: keepPreviousData,
  });
  const selected = query.data?.data.find((w) => w.id === openId);
  const columns: ColumnDef<WorkspaceRow>[] = [
    { id: "name", header: "Workspace", enableHiding: false, cell: ({ row }) => (
      <Button variant="link" size="sm" className="h-auto px-0" onClick={() => setOpenId(row.original.id)}>{row.original.name}</Button>
    ) },
    { id: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "active" ? "success" : "danger"}>{humanize(row.original.status)}</Badge> },
    { id: "plan", header: "Plan", cell: ({ row }) => humanize(row.original.plan ?? "none") },
    { id: "members", header: "Members", meta: { align: "right" }, cell: ({ row }) => formatNumber(row.original.members) },
    { id: "emails", header: "Emails this month", meta: { align: "right" }, cell: ({ row }) => formatNumber(row.original.usage.find((u) => u.meter === "emails")?.used ?? 0) },
    { id: "created", header: "Created", cell: ({ row }) => formatDate(row.original.created_at) },
  ];
  return (
    <>
      <PageHeader title="Workspaces" description="Every workspace with its plan and usage." />
      <DataTable label="Workspaces" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(w) => w.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()} searchPlaceholder="Search by name"
        filters={[{ key: "status", label: "Status", options: [{ value: "active", label: "Active" }, { value: "suspended", label: "Suspended" }] }]}
        empty={{ title: "No workspaces", description: "They appear when people sign up." }} />
      <Drawer open={Boolean(selected)} onOpenChange={(v) => !v && setOpenId(null)} title={selected?.name ?? "Workspace"}>
        {selected && <Detail row={selected} />}
      </Drawer>
    </>
  );
}

function Detail({ row }: { row: WorkspaceRow }) {
  const qc = useQueryClient();
  const reasonBlocked = useAdminReason();
  const [reason, setReason] = useState("");
  const suspended = row.status === "suspended";
  const action = suspended ? "reactivate" : "suspend";
  return (
    <div className="flex flex-col gap-4">
      <dl className="divide-y divide-line border-y border-line">
        {([["Status", humanize(row.status)], ["Type", humanize(row.workspace_type)], ["Plan", humanize(row.plan ?? "none")], ["Members", formatNumber(row.members)],
          ...row.usage.map((u) => [humanize(u.meter), `${formatNumber(u.used)} of ${formatNumber(u.limit)}`])] as [string, string][]).map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3 py-2"><dt className="text-muted">{k}</dt><dd className="tabular font-medium">{v}</dd></div>
        ))}
      </dl>
      <p className="break-all text-[13px] text-muted">Workspace id {row.id}</p>
      <ConfirmDialog danger={!suspended} title={`${humanize(action)} ${row.name}?`} confirmLabel={`${humanize(action)} workspace`}
        consequence={
          <div className="flex flex-col gap-3">
            <p>{suspended ? "Members can work again and background jobs resume." : "Members can only read, and sending and background jobs stop. No data is removed."}</p>
            <TextField label="Reason (recorded in the audit log)" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
        }
        trigger={<Button className="self-start" disabledReason={reasonBlocked}>{humanize(action)}</Button>}
        onConfirm={async () => {
          if (!reason.trim()) throw new Error("Give a reason.");
          await api.post(`/platform/workspaces/${row.id}/${action}`, { reason: reason.trim() });
          toast.success(suspended ? "Workspace reactivated" : "Workspace suspended");
          setReason("");
          await qc.invalidateQueries({ queryKey: ["platform"] });
        }} />
    </div>
  );
}
