import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState, type FormEvent } from "react";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, CheckboxField, ConfirmDialog, DataTable, Dialog, FormError, LoadingBlock, PageHeader, TextField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { SecretDialog } from "./SecretDialog";

interface Key { id: string; label: string; prefix: string; scopes: string[]; rate_limit_per_minute: number; created_at: string; last_used_at: string | null }

export default function ApiKeys() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState();
  const [secret, setSecret] = useState<string | null>(null);
  const key = ["ws", ws.id, "api-keys"];
  const query = useQuery({ queryKey: [...key, table.params], queryFn: ({ signal }) => api.list<Key>(wsPath(ws.id, "api-keys"), table.params, signal) });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const create = <NewKey onCreated={(raw) => { setSecret(raw); void refresh(); }} />;
  const columns: ColumnDef<Key>[] = [
    { id: "label", header: "Label", enableHiding: false, cell: ({ row }) => <span className="font-medium">{row.original.label}</span> },
    { id: "prefix", header: "Key", cell: ({ row }) => <code className="text-xs">{row.original.prefix}</code> },
    { id: "scopes", header: "Scopes", cell: ({ row }) => <span title={row.original.scopes.join(", ")}>{row.original.scopes.join(", ")}</span> },
    { id: "rate", header: "Per minute", meta: { align: "right" }, cell: ({ row }) => row.original.rate_limit_per_minute },
    { id: "used", header: "Last used", cell: ({ row }) => (row.original.last_used_at ? formatDateTime(row.original.last_used_at) : "Never") },
    { id: "created", header: "Created", cell: ({ row }) => formatDate(row.original.created_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" }, cell: ({ row: { original: k } }) => (
      <span className="inline-flex gap-1">
        <ConfirmDialog title={`Rotate ${k.label}?`} confirmLabel="Rotate key" consequence={<p>The current key stops working immediately and a new one is shown once.</p>}
          trigger={<Button size="sm" variant="ghost" aria-label={`Rotate ${k.label}`}>Rotate</Button>}
          onConfirm={async () => {
            const made = await api.post<{ key: string }>(wsPath(ws.id, `api-keys/${k.id}/rotate`));
            setSecret(made.key);
            await refresh();
          }} />
        <ConfirmDialog danger title={`Revoke ${k.label}?`} confirmLabel="Revoke key" consequence={<p>Anything using this key stops working. This cannot be undone.</p>}
          trigger={<Button size="sm" variant="ghost" aria-label={`Revoke ${k.label}`}>Revoke</Button>}
          onConfirm={async () => {
            await api.delete(wsPath(ws.id, `api-keys/${k.id}`));
            toast.success("Key revoked");
            await refresh();
          }} />
      </span>
    ) },
  ];
  return (
    <>
      <PageHeader title="API keys" description="For scripts and integrations. A key can never approve AI actions, manage people or handle money." actions={create} />
      <DataTable label="API keys" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(k) => k.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()} storageKey="api-keys"
        empty={{ title: "No API keys", description: "Create one to call the API from your own tools.", action: create }} />
      <p className="mt-4 text-[13px] text-muted">
        Send the key as an Authorization bearer token. Reference: <a className="text-accent underline" href="/api/v1/openapi.json" target="_blank" rel="noreferrer">OpenAPI description</a>.
      </p>
      <SecretDialog secret={secret} title="Your new API key" onClose={() => setSecret(null)} />
    </>
  );
}

function NewKey({ onCreated }: { onCreated: (raw: string) => void }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [rate, setRate] = useState("60");
  const [scopes, setScopes] = useState<string[]>([]);
  const [problem, setProblem] = useState<string>();
  const available = useQuery({
    queryKey: ["ws", ws.id, "api-key-scopes"],
    queryFn: ({ signal }) => api.get<string[]>(wsPath(ws.id, "api-keys/scopes"), undefined, signal),
    enabled: open,
  });
  const create = useMutation({
    mutationFn: () => api.post<{ key: string }>(wsPath(ws.id, "api-keys"), { label: label.trim(), scopes, rate_limit_per_minute: Number(rate) || 60 }),
    onSuccess: (r) => { setOpen(false); onCreated(r.key); create.reset(); },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!label.trim()) return setProblem("Name the key.");
    if (!scopes.length) return setProblem("Choose at least one scope.");
    setProblem(undefined);
    create.mutate();
  };
  return (
    <Dialog open={open} title="New API key" description="Give it only what it needs."
      onOpenChange={(v) => { setOpen(v); if (v) { setLabel(""); setScopes([]); setRate("60"); setProblem(undefined); create.reset(); } }}
      trigger={<Button variant="primary" permission="integrations.manage">Create key</Button>}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={problem ?? (create.isError ? errorMessage(create.error) : undefined)} />
        <TextField label="Label" maxLength={80} value={label} onChange={(e) => setLabel(e.target.value)} />
        <TextField label="Requests per minute" type="number" min={1} max={600} value={rate} onChange={(e) => setRate(e.target.value)} />
        <fieldset>
          <legend className="mb-2 font-medium">Scopes</legend>
          {available.isPending ? <LoadingBlock rows={3} /> : available.isError ? <p role="alert" className="text-danger">{errorMessage(available.error)}</p> : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {available.data.map((s) => (
                <CheckboxField key={s} label={<code className="text-xs">{s}</code>} checked={scopes.includes(s)}
                  onCheckedChange={(v) => setScopes((list) => (v === true ? [...list, s] : list.filter((x) => x !== s)))} />
              ))}
            </div>
          )}
        </fieldset>
        <Button type="submit" variant="primary" loading={create.isPending}>Create key</Button>
      </form>
    </Dialog>
  );
}
