import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Button, ConfirmDialog, Dialog, FormError, SelectField, TextField, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatNumber, humanize } from "@/lib/format";
import { LEAD_STATUSES, leadName, type Lead } from "../prospecting/types";
import { splitList, useLists } from "../prospecting/utils";

type Action = "status" | "tag" | "untag" | "add_to_list" | "assign" | "merge";
const TITLES: Record<Action, string> = {
  status: "Change status", tag: "Add tags", untag: "Remove tags", add_to_list: "Add to list",
  assign: "Assign owner", merge: "Merge leads",
};

export function BulkActions({ ids, rows, clear, listId, listType }: {
  ids: string[];
  rows: Lead[];
  clear: () => void;
  /** Set when inside a list. */
  listId?: string;
  listType?: "static" | "dynamic";
}) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canManageMembers = useCan("members.read");
  const [action, setAction] = useState<Action>();
  const done = async () => {
    clear();
    await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
  };
  const run = async (body: Record<string, unknown>) => {
    const path = listId ? `lists/${listId}/bulk-actions` : "leads/bulk";
    const r = await api.post<{ affected: number; errors: { reason: string }[] }>(wsPath(ws.id, path), { ids, ...body });
    if (r.errors.length) toast.error(`${r.errors.length} leads not changed`, r.errors[0]!.reason);
    else toast.success(`${formatNumber(r.affected)} leads updated`);
    await done();
  };
  const open = (a: Action) => () => setAction(a);
  return (
    <>
      <Button size="sm" permission="leads.write" onClick={open("status")}>Status</Button>
      <Button size="sm" permission="leads.write" onClick={open("tag")}>Tag</Button>
      <Button size="sm" permission="leads.write" onClick={open("untag")}>Untag</Button>
      <Button size="sm" permission="leads.write" onClick={open("add_to_list")}>Add to list</Button>
      {canManageMembers && <Button size="sm" permission="leads.write" onClick={open("assign")}>Assign</Button>}
      {ids.length >= 2 && ids.length <= 50 && <Button size="sm" permission="leads.delete" onClick={open("merge")}>Merge</Button>}
      {listId && listType === "static" && (
        <Button size="sm" permission="leads.write" onClick={() => void run({ action: "remove_from_list" }).catch((e) => toast.error("Not removed", errorMessage(e)))}>
          Remove from list
        </Button>
      )}
      <ConfirmDialog danger title="Delete the selected leads?" confirmLabel="Delete leads"
        consequence={<p>The leads are removed from every list. Contacts and companies stay. This cannot be undone.</p>}
        facts={[["Leads", formatNumber(ids.length)]]}
        trigger={<Button size="sm" variant="ghost" permission="leads.delete">Delete</Button>}
        onConfirm={() => run({ action: "delete" })} />
      {action && (
        <ActionDialog action={action} rows={rows.filter((r) => ids.includes(r.id))} onClose={() => setAction(undefined)}
          onApply={action === "merge"
            ? async (v) => {
              await api.post(wsPath(ws.id, "leads/merge"), { primary_id: v.primary, duplicate_ids: ids.filter((i) => i !== v.primary) });
              toast.success("Leads merged");
              await done();
            }
            : (v) => run({ action, ...v })} />
      )}
    </>
  );
}

function ActionDialog({ action, rows, onClose, onApply }: {
  action: Action;
  rows: Lead[];
  onClose: () => void;
  onApply: (values: Record<string, unknown>) => Promise<unknown>;
}) {
  const ws = useWorkspace();
  const lists = useLists();
  const members = useQuery({
    queryKey: ["ws", ws.id, "members"],
    enabled: action === "assign",
    queryFn: ({ signal }) => api.get<{ members: { user_id: string; name: string }[] }>(wsPath(ws.id, "members"), undefined, signal),
  });
  const [value, setValue] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const staticLists = (lists.data?.data ?? []).filter((l) => l.list_type === "static");
  const choose = (label: string, options: { value: string; label: string }[]) => (
    <SelectField label={label} value={value} onChange={(e) => setValue(e.target.value)}
      options={[{ value: "", label: "Choose" }, ...options]} />
  );
  return (
    <Dialog open onOpenChange={(v) => !v && !busy && onClose()} title={TITLES[action]}
      description={action === "merge" ? "Keep one lead; the others are merged into it. This cannot be undone." : undefined}>
      <form className="flex flex-col gap-4" onSubmit={async (e) => {
        e.preventDefault();
        if (!value && action !== "assign") return setError("Choose a value first.");
        setBusy(true);
        setError(undefined);
        try {
          await onApply(action === "status" ? { status: value }
            : action === "tag" || action === "untag" ? { tags: splitList(value) }
              : action === "add_to_list" ? { list_id: value }
                : action === "assign" ? { owner_id: value || null } : { primary: value });
          onClose();
        } catch (err) {
          setError(errorMessage(err));
          setBusy(false);
        }
      }}>
        <FormError message={error} />
        {action === "status" && choose("New status", LEAD_STATUSES.map((s) => ({ value: s, label: humanize(s) })))}
        {(action === "tag" || action === "untag") && <TextField label="Tags" hint="Separate with commas." value={value} onChange={(e) => setValue(e.target.value)} />}
        {action === "add_to_list" && (staticLists.length === 0 && !lists.isPending
          ? <p className="text-muted">There are no static lists yet. Create one on the Lists page.</p>
          : choose("List", staticLists.map((l) => ({ value: l.id, label: l.name }))))}
        {action === "assign" && (
          <SelectField label="Owner" value={value} onChange={(e) => setValue(e.target.value)}
            options={[{ value: "", label: "Nobody" }, ...(members.data?.members ?? []).map((m) => ({ value: m.user_id, label: m.name }))]} />
        )}
        {action === "merge" && choose("Lead to keep", rows.map((r) => ({ value: r.id, label: `${leadName(r)}${r.company ? `, ${r.company.name}` : ""}` })))}
        <Button type="submit" variant="primary" loading={busy}>{TITLES[action]}</Button>
      </form>
    </Dialog>
  );
}
