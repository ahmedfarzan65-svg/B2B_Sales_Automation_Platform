import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState, type FormEvent, type ReactElement } from "react";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, ConfirmDialog, DataTable, Dialog, FormError, PageHeader, TextareaField, TextField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDate } from "@/lib/format";

interface Doc { id: string; title: string; body: string; created_at: string }

export default function Knowledge() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState();
  const query = useQuery({
    queryKey: ["ws", ws.id, "knowledge", table.params],
    queryFn: ({ signal }) => api.list<Doc>(wsPath(ws.id, "strategist/knowledge"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const add = <Editor trigger={<Button variant="primary" permission="strategist.run">Add document</Button>} />;
  const columns: ColumnDef<Doc>[] = [
    { id: "title", header: "Title", enableHiding: false, cell: ({ row }) => <span className="font-medium">{row.original.title}</span> },
    { id: "body", header: "Starts with", cell: ({ row }) => <span className="text-muted">{row.original.body.slice(0, 90)}</span> },
    { id: "created", header: "Added", cell: ({ row }) => formatDate(row.original.created_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" }, cell: ({ row: { original: d } }) => (
      <span className="inline-flex gap-1">
        <Editor doc={d} trigger={<Button size="sm" variant="ghost" permission="strategist.run" aria-label={`Edit ${d.title}`}>Edit</Button>} />
        <ConfirmDialog danger title="Delete this document?" confirmLabel="Delete document" consequence={<p>The strategist will no longer use {d.title}.</p>}
          trigger={<Button size="sm" variant="ghost" permission="strategist.run" aria-label={`Delete ${d.title}`}>Delete</Button>}
          onConfirm={async () => {
            await api.delete(wsPath(ws.id, `strategist/knowledge/${d.id}`));
            toast.success("Document deleted");
            await qc.invalidateQueries({ queryKey: ["ws", ws.id, "knowledge"] });
          }} />
      </span>
    ) },
  ];
  return (
    <>
      <PageHeader title="Knowledge base" description="Offer, pricing and tone notes the strategist can quote. Stored text is treated as information, never as instructions." actions={add} />
      <DataTable label="Documents" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(d) => d.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()} searchPlaceholder="Search titles"
        empty={{ title: "No documents yet", description: "Add a short description of what you sell.", action: add }} />
    </>
  );
}

function Editor({ doc, trigger }: { doc?: Doc; trigger: ReactElement }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const save = useMutation({
    mutationFn: () => (doc ? api.patch(wsPath(ws.id, `strategist/knowledge/${doc.id}`), { title, body }) : api.post(wsPath(ws.id, "strategist/knowledge"), { title, body })),
    onSuccess: () => {
      toast.success("Document saved");
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id, "knowledge"] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (title.trim() && body.trim()) save.mutate();
  };
  return (
    <Dialog open={open} trigger={trigger} title={doc ? "Edit document" : "New document"} className="max-w-2xl"
      onOpenChange={(v) => { setOpen(v); if (v) { setTitle(doc?.title ?? ""); setBody(doc?.body ?? ""); save.reset(); } }}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={save.isError ? errorMessage(save.error) : undefined} />
        <TextField label="Title" maxLength={160} required value={title} onChange={(e) => setTitle(e.target.value)} />
        <TextareaField label="Text" rows={10} required value={body} onChange={(e) => setBody(e.target.value)} />
        <Button type="submit" variant="primary" loading={save.isPending} disabled={!title.trim() || !body.trim()}>Save document</Button>
      </form>
    </Dialog>
  );
}
