import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState, type FormEvent } from "react";

import { Badge, Button, ConfirmDialog, DataTable, FormError, PageHeader, Panel, TextField, toast, useTableState } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { useAdminReason } from "./shared";

interface Entry { id: string; email: string; reason: string; source: string; created_at: string }

export default function Suppressions() {
  const qc = useQueryClient();
  const blocked = useAdminReason();
  const table = useTableState();
  const [email, setEmail] = useState("");
  const key = ["platform", "suppressions"];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Entry>("/platform/suppressions", table.params, signal),
    placeholderData: keepPreviousData,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const add = useMutation({
    mutationFn: () => api.post("/platform/suppressions", { email: email.trim() }),
    onSuccess: () => { toast.success("Address suppressed for every workspace"); setEmail(""); void refresh(); },
  });
  const columns: ColumnDef<Entry>[] = [
    { id: "email", header: "Email", enableHiding: false, cell: ({ row }) => <span className="break-all font-medium">{row.original.email}</span> },
    { id: "reason", header: "Reason", cell: ({ row }) => <Badge>{humanize(row.original.reason)}</Badge> },
    { id: "added", header: "Added", cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" },
      cell: ({ row: { original: e } }) => (
        <ConfirmDialog danger title={`Allow email to ${e.email}?`} confirmLabel="Remove from list"
          consequence={<p>Workspaces can email this address again.</p>}
          trigger={<Button size="sm" variant="ghost" aria-label={`Remove ${e.email}`}
            disabledReason={blocked ?? (e.reason === "manual" ? undefined : "Opt-outs, bounces and complaints cannot be removed.")}>Remove</Button>}
          onConfirm={async () => { await api.delete(`/platform/suppressions/${e.id}`); await refresh(); }} />
      ) },
  ];
  return (
    <>
      <PageHeader title="Global suppression" description="Addresses that no workspace can email." />
      <div className="flex flex-col gap-4">
        <Panel title="Suppress an address" className="max-w-3xl">
          <form noValidate className="flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); if (email.trim()) add.mutate(); }}>
            <div className="w-full"><FormError message={add.isError ? errorMessage(add.error) : undefined} /></div>
            <TextField className="flex-1 basis-64" label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Button type="submit" variant="primary" loading={add.isPending} disabled={!email.trim()} disabledReason={blocked}>Suppress address</Button>
          </form>
        </Panel>
        <DataTable label="Global suppression list" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
          getRowId={(e) => e.id} loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
          searchPlaceholder="Search by email"
          empty={{ title: "No globally suppressed addresses", description: "Use the form above when an address must never be emailed by any workspace." }} />
      </div>
    </>
  );
}
