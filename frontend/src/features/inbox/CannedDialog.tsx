import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, ConfirmDialog, Dialog, ErrorState, FormError, LoadingBlock, TextareaField, TextField, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";

export interface Canned { id: string; name: string; body: string }

export const useCanned = () => {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "canned"],
    queryFn: ({ signal }) => api.list<Canned>(wsPath(ws.id, "inbox/canned-replies"), { page_size: 200 }, signal),
  });
};

export function CannedDialog() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const query = useCanned();
  const [editing, setEditing] = useState<{ id?: string; name: string; body: string }>({ name: "", body: "" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "canned"] });
  const save = useMutation({
    mutationFn: () => {
      const data = { name: editing.name.trim(), body: editing.body };
      return editing.id
        ? api.patch(wsPath(ws.id, `inbox/canned-replies/${editing.id}`), data)
        : api.post(wsPath(ws.id, "inbox/canned-replies"), data);
    },
    onSuccess: async () => {
      toast.success("Saved reply stored");
      setEditing({ name: "", body: "" });
      await refresh();
    },
  });
  return (
    <Dialog title="Saved replies" description="Answers your team reuses." trigger={<Button>Saved replies</Button>}>
      <div className="flex flex-col gap-4">
        {query.isPending ? <LoadingBlock rows={2} /> : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} /> : (
          query.data.data.length === 0 ? <p className="text-muted">No saved replies yet. Add the first one below.</p> : (
            <ul className="divide-y divide-line rounded-control border border-line">
              {query.data.data.map((c) => (
                <li key={c.id} className="flex items-center gap-2 px-3 py-2">
                  <span className="min-w-0 flex-1 truncate font-medium">{c.name}</span>
                  <Button size="sm" variant="ghost" permission="inbox.write" onClick={() => setEditing(c)}>Edit</Button>
                  <ConfirmDialog danger title={`Delete ${c.name}?`} confirmLabel="Delete reply" consequence={<p>It is removed for the whole team.</p>}
                    trigger={<Button size="sm" variant="ghost" permission="inbox.write">Delete</Button>}
                    onConfirm={async () => {
                      await api.delete(wsPath(ws.id, `inbox/canned-replies/${c.id}`));
                      await refresh();
                    }} />
                </li>
              ))}
            </ul>
          )
        )}
        <form className="flex flex-col gap-3 border-t border-line pt-4" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
          <TextField label={editing.id ? "Name (editing)" : "Name"} maxLength={120} value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
          <TextareaField label="Reply text" maxLength={5000} value={editing.body} onChange={(e) => setEditing({ ...editing, body: e.target.value })} />
          <FormError message={save.error ? errorMessage(save.error) : undefined} />
          <div className="flex gap-2">
            <Button type="submit" variant="primary" permission="inbox.write" loading={save.isPending}
              disabledReason={!editing.name.trim() || !editing.body.trim() ? "Add a name and text." : undefined}>
              {editing.id ? "Update reply" : "Add reply"}
            </Button>
            {editing.id && <Button onClick={() => setEditing({ name: "", body: "" })}>Cancel</Button>}
          </div>
        </form>
      </div>
    </Dialog>
  );
}
