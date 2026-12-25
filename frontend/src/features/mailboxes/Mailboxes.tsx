import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, CheckboxField, ConfirmDialog, DataTable, Drawer, FormError, PageHeader, TextField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, humanize } from "@/lib/format";
import { ConnectDialog } from "./ConnectDialog";
import { PROVIDER_LABEL, type Mailbox } from "./types";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const tone = { active: "success", paused: "warning", error: "danger", disconnected: "neutral" } as const;

export default function Mailboxes() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canManage = useCan("mailboxes.manage");
  const [search] = useSearchParams();
  const table = useTableState({ filterKeys: ["status"] });
  const [editing, setEditing] = useState<Mailbox | null>(null);
  const key = ["ws", ws.id, "mailboxes"];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Mailbox>(wsPath(ws.id, "mailboxes"), table.params, signal),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const action = useMutation({
    mutationFn: ({ id, verb }: { id: string; verb: "pause" | "resume" | "sync" }) => api.post(wsPath(ws.id, `mailboxes/${id}/${verb}`), {}),
    onSuccess: (_, { verb }) => toast.success(verb === "sync" ? "Checking for new mail" : verb === "pause" ? "Mailbox paused" : "Mailbox resumed"),
    onError: (e) => toast.error("Action failed", errorMessage(e)),
    onSettled: refresh,
  });

  const columns: ColumnDef<Mailbox>[] = [
    { id: "email", header: "Mailbox", enableHiding: false, cell: ({ row: { original: m } }) => (
      <span className="flex flex-col py-1 leading-tight"><span className="truncate font-medium" title={m.email}>{m.email}</span>{m.sender_name && <span className="truncate text-[13px] text-muted" title={m.sender_name}>{m.sender_name}</span>}</span>
    ) },
    { id: "provider", header: "Type", cell: ({ row }) => <Badge>{PROVIDER_LABEL[row.original.provider]}</Badge> },
    { id: "status", header: "Status", cell: ({ row: { original: m } }) => (
      <span className="inline-flex items-center gap-2" title={m.pause_reason || undefined}>
        <Badge tone={tone[m.status]}>{humanize(m.status)}</Badge>
        {m.pause_reason && <span className="truncate text-[13px] text-muted">{m.pause_reason}</span>}
      </span>
    ) },
    { id: "health", header: "Health", meta: { align: "right" }, cell: ({ row }) => Math.round(Number(row.original.health_score)) },
    { id: "cap", header: "Today / limit", meta: { align: "right" }, cell: ({ row }) => `${row.original.todays_cap} / ${row.original.daily_limit}` },
    { id: "domain", header: "Domain", cell: ({ row: { original: m } }) =>
      m.domain_authenticated === null ? <Badge tone="warning">Not checked</Badge>
        : <Badge tone={m.domain_authenticated ? "success" : "danger"}>{m.domain_authenticated ? "Authenticated" : "Failing"}</Badge> },
    { id: "synced", header: "Last sync", cell: ({ row }) => formatDateTime(row.original.last_synced_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right", className: "max-w-none" },
      cell: ({ row: { original: m } }) => m.status === "disconnected" ? null : (
        <span className="inline-flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => setEditing(m)}>{canManage ? "Settings" : "View"}</Button>
          <Button size="sm" variant="ghost" permission="mailboxes.manage" onClick={() => action.mutate({ id: m.id, verb: m.status === "active" ? "pause" : "resume" })}>
            {m.status === "active" ? "Pause" : "Resume"}
          </Button>
          {m.provider !== "sandbox" && <Button size="sm" variant="ghost" permission="mailboxes.manage" onClick={() => action.mutate({ id: m.id, verb: "sync" })}>Sync</Button>}
          <ConfirmDialog danger title={`Disconnect ${m.email}?`} confirmLabel="Disconnect mailbox"
            consequence={<p>Stored credentials are deleted and access is revoked where the provider allows it. Campaigns stop sending from this address.</p>}
            trigger={<Button size="sm" variant="ghost" permission="mailboxes.manage">Disconnect</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `mailboxes/${m.id}`));
              toast.success("Mailbox disconnected");
              await refresh();
            }} />
        </span>
      ) },
  ];

  const connect = <ConnectDialog onConnected={refresh} />;
  return (
    <>
      <PageHeader title="Mailboxes" description="Addresses your campaigns send from, with their limits and warm-up." actions={connect} />
      {search.get("connected") && <p role="status" className="mb-4 rounded-control border border-success/30 bg-success-soft px-3 py-2">Mailbox connected.</p>}
      {search.get("error") && <p role="alert" className="mb-4 rounded-control border border-danger/30 bg-danger-soft px-3 py-2">The sign-in was not completed, so nothing was connected. Try again.</p>}
      <DataTable label="Mailboxes" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(m) => m.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()} searchPlaceholder="Search by address"
        filters={[{ key: "status", label: "Status", options: Object.keys(tone).map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No mailbox connected", description: "Connect an address to send campaigns. A sandbox mailbox lets you try the flow safely.", action: connect }} />
      <Drawer open={Boolean(editing)} onOpenChange={(v) => !v && setEditing(null)} title={editing?.email ?? "Mailbox"} description="Limits, warm-up and sending window.">
        {editing && <Settings key={editing.id} mailbox={editing} readOnly={!canManage} onSaved={async () => { setEditing(null); await refresh(); }} />}
      </Drawer>
    </>
  );
}

function Settings({ mailbox, readOnly, onSaved }: { mailbox: Mailbox; readOnly: boolean; onSaved: () => unknown }) {
  const ws = useWorkspace();
  const [d, setD] = useState({
    sender_name: mailbox.sender_name, daily_limit: mailbox.daily_limit, warmup_enabled: mailbox.warmup_enabled,
    warmup_start: mailbox.warmup_start, warmup_step: mailbox.warmup_step, sending_window: mailbox.sending_window,
  });
  const set = (p: Partial<typeof d>) => setD((x) => ({ ...x, ...p }));
  const save = useMutation({
    mutationFn: () => api.patch(wsPath(ws.id, `mailboxes/${mailbox.id}`), d),
    onSuccess: async () => { toast.success("Mailbox settings saved"); await onSaved(); },
  });
  const num = (v: string) => Math.max(0, Math.floor(Number(v) || 0));
  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <TextField label="Sender name" disabled={readOnly} maxLength={120} value={d.sender_name} onChange={(e) => set({ sender_name: e.target.value })} />
      <TextField label="Daily limit" type="number" min={1} disabled={readOnly} value={d.daily_limit} onChange={(e) => set({ daily_limit: num(e.target.value) })}
        hint="Real mailboxes are capped at 2,000 a day." />
      <CheckboxField label="Warm up this mailbox" hint="Starts low and raises the daily cap each day." disabled={readOnly}
        checked={d.warmup_enabled} onCheckedChange={(v) => set({ warmup_enabled: v === true })} />
      {d.warmup_enabled && (
        <>
          <div className="grid grid-cols-2 gap-3">
            <TextField label="Start at" type="number" min={1} max={500} disabled={readOnly} value={d.warmup_start} onChange={(e) => set({ warmup_start: num(e.target.value) })} />
            <TextField label="Add per day" type="number" min={0} max={100} disabled={readOnly} value={d.warmup_step} onChange={(e) => set({ warmup_step: num(e.target.value) })} />
          </div>
          <Ramp start={d.warmup_start} step={d.warmup_step} limit={d.daily_limit} />
        </>
      )}
      <fieldset disabled={readOnly}>
        <legend className="mb-1.5 font-medium">Sending days and hours</legend>
        <div className="flex flex-wrap gap-2">
          {DAYS.map((day, i) => {
            const on = d.sending_window.days.includes(i);
            return (
              <button key={day} type="button" aria-pressed={on}
                onClick={() => set({ sending_window: { ...d.sending_window, days: on ? d.sending_window.days.filter((x) => x !== i) : [...d.sending_window.days, i].sort() } })}
                className={cn("h-9 w-11 rounded-control border", on ? "border-accent bg-accent text-on-accent" : "border-line-strong")}>{day}</button>
            );
          })}
        </div>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <TextField label="From" type="time" value={d.sending_window.start} onChange={(e) => set({ sending_window: { ...d.sending_window, start: e.target.value } })} />
          <TextField label="Until" type="time" value={d.sending_window.end} onChange={(e) => set({ sending_window: { ...d.sending_window, end: e.target.value } })} />
        </div>
      </fieldset>
      <FormError message={save.error ? errorMessage(save.error) : undefined} />
      <Button type="submit" variant="primary" permission="mailboxes.manage" loading={save.isPending}>Save settings</Button>
    </form>
  );
}

/** The first 14 days of the warm-up ramp as bars. */
function Ramp({ start, step, limit }: { start: number; step: number; limit: number }) {
  const caps = Array.from({ length: 14 }, (_, i) => Math.min(limit, start + step * i));
  const max = Math.max(...caps, 1);
  return (
    <figure>
      <div className="flex h-20 items-end gap-1" aria-hidden>
        {caps.map((c, i) => <span key={i} className="flex-1 rounded-t-control bg-accent/70" style={{ height: `${(c / max) * 100}%` }} />)}
      </div>
      <figcaption className="mt-1 text-[13px] text-muted">Day 1: {caps[0]} messages. Day 14: {caps[13]} messages.</figcaption>
    </figure>
  );
}
