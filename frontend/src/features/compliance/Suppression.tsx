import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Download, Plus, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, DataTable, Dialog, Field, FormError, PageHeader, TextField, toast, useTableState, controlStyles } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

interface Entry { id: string; email: string; reason: string; source: string; created_at: string }
const REASONS = ["manual", "import", "unsubscribe", "hard_bounce", "complaint", "dsar"];
/** Only these may be removed; opt-outs, bounces and complaints are permanent (server enforced). */
const REMOVABLE = ["manual", "import"];

export default function Suppression() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: ["reason"] });
  const key = ["ws", ws.id, "suppressions"];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Entry>(wsPath(ws.id, "suppressions"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const exportCsv = useMutation({
    mutationFn: () => api.download(wsPath(ws.id, "suppressions/export"), "suppressions.csv", { q: table.q, ...table.filters }),
    onError: (e) => toast.error("Export failed", errorMessage(e)),
  });
  const columns: ColumnDef<Entry>[] = [
    { id: "email", header: "Email", enableHiding: false, cell: ({ row }) => <span className="font-medium">{row.original.email}</span> },
    { id: "reason", header: "Reason", cell: ({ row }) => <Badge>{humanize(row.original.reason)}</Badge> },
    { id: "source", header: "Source", cell: ({ row }) => humanize(row.original.source || "unknown") },
    { id: "created", header: "Added", cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" },
      cell: ({ row: { original: e } }) => (
        <ConfirmDialog danger title={`Allow email to ${e.email}?`} confirmLabel="Remove from list"
          consequence={<p>Future campaigns may email this address again.</p>}
          trigger={<Button size="sm" variant="ghost" permission="compliance.manage"
            disabledReason={REMOVABLE.includes(e.reason) ? undefined : "Opt-outs, bounces and complaints cannot be removed."}>Remove</Button>}
          onConfirm={async () => { await api.delete(wsPath(ws.id, `suppressions/${e.id}`)); toast.success("Address removed"); await refresh(); }} />
      ) },
  ];
  return (
    <>
      <PageHeader title="Suppression list" description="Addresses that are never emailed from this workspace."
        actions={
          <>
            <Button onClick={() => exportCsv.mutate()} loading={exportCsv.isPending}><Download />Export CSV</Button>
            <ImportDialog onDone={refresh} />
            <AddDialog onDone={refresh} />
          </>
        } />
      <DataTable label="Suppression list" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(e) => e.id}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()} searchPlaceholder="Search by email"
        filters={[{ key: "reason", label: "Reason", options: REASONS.map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No suppressed addresses", description: "Unsubscribes and bounces are added automatically. You can also add or import addresses." }} />
    </>
  );
}

function AddDialog({ onDone }: { onDone: () => unknown }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const add = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, "suppressions"), { email: email.trim() }),
    onSuccess: async () => { toast.success("Address suppressed"); setEmail(""); setOpen(false); await onDone(); },
  });
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); add.reset(); }} title="Add an address" description="Sequences to this address stop at once."
      trigger={<Button variant="primary" permission="compliance.manage"><Plus />Add address</Button>}>
      <form noValidate className="flex flex-col gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
        <TextField label="Email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <FormError message={add.error ? errorMessage(add.error) : undefined} />
        <Button type="submit" variant="primary" loading={add.isPending} disabled={!email.trim()}>Suppress address</Button>
      </form>
    </Dialog>
  );
}

function ImportDialog({ onDone }: { onDone: () => unknown }) {
  const ws = useWorkspace();
  const [file, setFile] = useState<File | null>(null);
  const run = useMutation({
    mutationFn: () => {
      const data = new FormData();
      data.append("file", file!);
      return api.post<{ added: number; already_suppressed: number; invalid: number }>(wsPath(ws.id, "suppressions/import"), data);
    },
    onSuccess: onDone,
  });
  const tooBig = file && file.size > 5 * 1024 * 1024;
  return (
    <Dialog onOpenChange={() => { setFile(null); run.reset(); }} title="Import addresses" description="A UTF-8 CSV with an email column, up to 5 MB."
      trigger={<Button permission="compliance.manage"><Upload />Import CSV</Button>}>
      <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
        <Field label="CSV file" error={tooBig ? "The file is larger than 5 MB." : undefined}>
          {(aria) => <input {...aria} type="file" accept=".csv,text/csv" className={`${controlStyles} py-2`} onChange={(e) => { setFile(e.target.files?.[0] ?? null); run.reset(); }} />}
        </Field>
        <FormError message={run.error ? errorMessage(run.error) : undefined} />
        {run.data && <p role="status">{run.data.added} added, {run.data.already_suppressed} already on the list, {run.data.invalid} invalid rows skipped.</p>}
        <Button type="submit" variant="primary" loading={run.isPending} disabled={!file || Boolean(tooBig)}>Import</Button>
      </form>
    </Dialog>
  );
}
