import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, CheckboxField, ConfirmDialog, Dialog, EmptyState, ErrorState, FormError, LoadingBlock, PageHeader, Panel,
  SelectField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { useMembers, usePipelines } from "./queries";

type Trigger = "reply_received" | "deal_stage_changed" | "lead_created";
interface Action { type: "create_task" | "notify" | "set_lead_status"; title?: string; due_in_days?: number; assignee_id?: string; message?: string; user_id?: string; status?: string }
interface Rule {
  id: string; name: string; trigger: Trigger; conditions: { labels?: string[]; stage_id?: string }; actions: Action[];
  enabled: boolean; run_count: number; last_run_at: string | null; last_error: string;
}

const TRIGGERS: Record<Trigger, string> = { reply_received: "A reply arrives", deal_stage_changed: "A deal changes stage", lead_created: "A lead is added" };
const LABELS = ["interested", "meeting_request", "question", "not_interested", "unsubscribe", "out_of_office"];
const STATUSES = ["contacted", "replied", "won", "lost"];

function describe(a: Action) {
  if (a.type === "create_task") return `create the task "${a.title}" due in ${a.due_in_days} days`;
  if (a.type === "notify") return `notify ${a.user_id ? "a team member" : "everyone"}: "${a.message}"`;
  return `mark the lead ${a.status}`;
}

function summary(r: Rule) {
  const only = r.conditions.labels?.length ? ` marked ${r.conditions.labels.map((l) => humanize(l).toLowerCase()).join(" or ")}`
    : r.conditions.stage_id ? " to the chosen stage" : "";
  return `When ${TRIGGERS[r.trigger].toLowerCase()}${only}, ${r.actions.map(describe).join(" and ")}.`;
}

export default function Automations() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const key = ["ws", ws.id, "automations"];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.list<Rule>(wsPath(ws.id, "automations"), { page_size: 100 }, signal).then((r) => r.data),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const toggle = useMutation({
    mutationFn: (r: Rule) => api.patch(wsPath(ws.id, `automations/${r.id}`), { enabled: !r.enabled }),
    onError: (e) => toast.error("Rule not changed", errorMessage(e)),
    onSettled: refresh,
  });
  return (
    <>
      <PageHeader title="Automations" description="Rules that create tasks, notify people or update a lead when something happens. They never send email."
        actions={<Button variant="primary" permission="workspace.configure" onClick={() => setEditing("new")}>New rule</Button>} />
      <Panel flush className="max-w-4xl">
        {query.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
          : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.length === 0 ? <EmptyState title="No rules yet" description="For example: when an interested reply arrives, create a task to send pricing." />
          : (
            <ul>
              {query.data.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3 last:border-0">
                  <div className="min-w-0 flex-1 basis-72">
                    <p className="break-words font-medium">{r.name}</p>
                    <p className="break-words text-muted">{summary(r)}</p>
                    <p className="text-[13px] text-muted">Ran {r.run_count} times{r.last_run_at ? `, last ${formatDateTime(r.last_run_at)}` : ""}.</p>
                    {r.last_error && <p className="text-[13px] text-danger">Last run failed: {r.last_error}</p>}
                  </div>
                  <Badge tone={r.enabled ? "success" : "neutral"}>{r.enabled ? "On" : "Off"}</Badge>
                  <Button size="sm" permission="workspace.configure" disabled={toggle.isPending} aria-label={`Turn ${r.enabled ? "off" : "on"} ${r.name}`}
                    onClick={() => toggle.mutate(r)}>{r.enabled ? "Turn off" : "Turn on"}</Button>
                  <Button size="sm" variant="ghost" permission="workspace.configure" aria-label={`Edit ${r.name}`} onClick={() => setEditing(r)}>Edit</Button>
                  <ConfirmDialog danger title={`Delete ${r.name}?`} confirmLabel="Delete rule" consequence={<p>Tasks it already created stay.</p>}
                    trigger={<Button size="sm" variant="ghost" permission="workspace.configure" aria-label={`Delete ${r.name}`}>Delete</Button>}
                    onConfirm={async () => { await api.delete(wsPath(ws.id, `automations/${r.id}`)); await refresh(); }} />
                </li>
              ))}
            </ul>
          )}
      </Panel>
      {editing && <RuleDialog rule={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={refresh} />}
    </>
  );
}

function RuleDialog({ rule, onClose, onSaved }: { rule: Rule | null; onClose: () => void; onSaved: () => unknown }) {
  const ws = useWorkspace();
  const members = useMembers().data ?? [];
  const pipelines = usePipelines().data ?? [];
  const [name, setName] = useState(rule?.name ?? "");
  const [trigger, setTrigger] = useState<Trigger>(rule?.trigger ?? "reply_received");
  const [labels, setLabels] = useState<string[]>(rule?.conditions.labels ?? []);
  const [stage, setStage] = useState(rule?.conditions.stage_id ?? "");
  const [actions, setActions] = useState<Action[]>(rule?.actions ?? [{ type: "create_task", title: "", due_in_days: 1 }]);
  const change = (i: number, next: Action) => setActions((list) => list.map((a, j) => (j === i ? next : a)));
  const save = useMutation({
    mutationFn: () => {
      const body = {
        name: name.trim(), trigger, actions,
        conditions: trigger === "reply_received" ? { labels } : trigger === "deal_stage_changed" && stage ? { stage_id: stage } : {},
      };
      return rule ? api.patch(wsPath(ws.id, `automations/${rule.id}`), body) : api.post(wsPath(ws.id, "automations"), body);
    },
    onSuccess: () => { toast.success("Rule saved"); void onSaved(); onClose(); },
  });
  const people = (first: string) => [{ value: "", label: first }, ...members.map((m) => ({ value: m.user_id, label: m.name || m.email }))];
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={rule ? "Edit rule" : "New rule"}>
      <form className="flex flex-col gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }}>
        <FormError message={save.isError ? errorMessage(save.error) : undefined} />
        <TextField label="Name" maxLength={100} required value={name} onChange={(e) => setName(e.target.value)} />
        <SelectField label="When" value={trigger} onChange={(e) => setTrigger(e.target.value as Trigger)}
          options={Object.entries(TRIGGERS).map(([value, label]) => ({ value, label }))} />
        {trigger === "reply_received" && (
          <fieldset className="flex flex-col gap-1">
            <legend className="mb-1 font-medium">Only these replies (none ticked means any reply from a person)</legend>
            {LABELS.map((l) => <CheckboxField key={l} label={humanize(l)} checked={labels.includes(l)}
              onCheckedChange={(on) => setLabels(on === true ? [...labels, l] : labels.filter((x) => x !== l))} />)}
          </fieldset>
        )}
        {trigger === "deal_stage_changed" && (
          <SelectField label="Stage" value={stage} onChange={(e) => setStage(e.target.value)} options={[
            { value: "", label: "Any stage" },
            ...pipelines.flatMap((p) => p.stages.map((s) => ({ value: s.id, label: `${p.name}: ${s.name}` }))),
          ]} />
        )}
        {actions.map((a, i) => (
          <fieldset key={i} className="flex min-w-0 flex-col gap-3 border-t border-line pt-3">
            <SelectField label={`Action ${i + 1}`} value={a.type} options={[
              { value: "create_task", label: "Create a task" }, { value: "notify", label: "Send a notification" }, { value: "set_lead_status", label: "Set the lead's status" },
            ]} onChange={(e) => {
              const type = e.target.value as Action["type"];
              change(i, type === "create_task" ? { type, title: "", due_in_days: 1 } : type === "notify" ? { type, message: "" } : { type, status: "contacted" });
            }} />
            {a.type === "create_task" && (
              <>
                <TextField label="Task title" maxLength={200} value={a.title ?? ""} onChange={(e) => change(i, { ...a, title: e.target.value })} />
                <TextField label="Due in days" type="number" min={0} max={365} value={a.due_in_days ?? 1} onChange={(e) => change(i, { ...a, due_in_days: Number(e.target.value) })} />
                <SelectField label="Assign to" value={a.assignee_id ?? ""} options={people("The owner, if there is one")}
                  onChange={(e) => change(i, { ...a, assignee_id: e.target.value || undefined })} />
              </>
            )}
            {a.type === "notify" && (
              <>
                <TextField label="Message" maxLength={200} value={a.message ?? ""} onChange={(e) => change(i, { ...a, message: e.target.value })} />
                <SelectField label="Who" value={a.user_id ?? ""} options={people("Everyone")} onChange={(e) => change(i, { ...a, user_id: e.target.value || undefined })} />
              </>
            )}
            {a.type === "set_lead_status" && (
              <SelectField label="Status" value={a.status} options={STATUSES.map((value) => ({ value, label: humanize(value) }))}
                onChange={(e) => change(i, { ...a, status: e.target.value })} />
            )}
            {actions.length > 1 && <div><Button size="sm" variant="ghost" onClick={() => setActions(actions.filter((_, j) => j !== i))}>Remove action</Button></div>}
          </fieldset>
        ))}
        {actions.length < 3 && <div><Button size="sm" onClick={() => setActions([...actions, { type: "notify", message: "" }])}>Add another action</Button></div>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" loading={save.isPending} disabled={!name.trim()}>Save rule</Button>
        </div>
      </form>
    </Dialog>
  );
}
