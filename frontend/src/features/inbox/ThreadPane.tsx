import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, controlStyles, ConfirmDialog, ErrorState, FormError, LoadingBlock, Menu, MenuItem, TextareaField, TextField, toast, Dialog,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, humanize } from "@/lib/format";
import { useCanned } from "./CannedDialog";
import { CLASS_TONE, sender, type ThreadDetail } from "./types";

const newKey = () => (crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`).slice(0, 64);

export function snoozePresets(now = new Date()) {
  const at = (days: number, hour: number) => {
    const d = new Date(now);
    d.setDate(d.getDate() + days);
    d.setHours(hour, 0, 0, 0);
    return d;
  };
  const later = new Date(now.getTime() + 3 * 3600_000);
  const monday = ((8 - now.getDay()) % 7) || 7;
  return [
    { label: "In 3 hours", until: later },
    { label: "Tomorrow morning", until: at(1, 9) },
    { label: "Next Monday", until: at(monday, 9) },
  ];
}

export function ThreadPane({ threadId }: { threadId: string }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canWrite = useCan("inbox.write");
  const key = ["ws", ws.id, "inbox", "thread", threadId];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<ThreadDetail>(wsPath(ws.id, `inbox/threads/${threadId}`), undefined, signal),
    refetchInterval: 30_000,
  });
  const members = useQuery({
    queryKey: ["ws", ws.id, "members"],
    queryFn: ({ signal }) => api.get<{ members: { user_id: string; name: string }[] }>(wsPath(ws.id, "members"), undefined, signal),
    enabled: canWrite,
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "inbox"] });
  // Opening a thread marks it read on the server, so the list is refreshed once.
  const loaded = query.data?.id;
  useEffect(() => {
    if (loaded) void qc.invalidateQueries({ queryKey: ["ws", ws.id, "inbox", "list"] });
  }, [loaded, qc, ws.id]);

  const assign = useMutation({
    mutationFn: (user_id: string | null) => api.post(wsPath(ws.id, `threads/${threadId}/assign`), { user_id }),
    onSuccess: () => toast.success("Assignment saved"),
    onError: (e) => toast.error("Not assigned", errorMessage(e)),
    onSettled: refresh,
  });
  const snooze = useMutation({
    mutationFn: (until: Date | null) => api.post(wsPath(ws.id, `threads/${threadId}/snooze`), { until: until?.toISOString() ?? null }),
    onSuccess: (_, until) => toast.success(until ? `Snoozed until ${formatDateTime(until.toISOString())}` : "Back in the inbox"),
    onError: (e) => toast.error("Not snoozed", errorMessage(e)),
    onSettled: refresh,
  });

  if (query.isPending) return <div className="p-4"><LoadingBlock label="Loading conversation" /></div>;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const t = query.data;

  return (
    <article aria-label={t.subject || "Conversation"} className="flex min-w-0 flex-col">
      <header className="border-b border-line p-4">
        <h2 className="break-words text-xl">{t.subject || "(no subject)"}</h2>
        <p className="mt-1 break-words text-muted">
          {sender(t)}{t.contact && t.contact.name ? ` · ${t.contact.email}` : ""} · via {t.mailbox.email}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {t.classification && <Badge tone={CLASS_TONE[t.classification]}>{humanize(t.classification)}</Badge>}
          {t.needs_review && <Link to={`/app/w/${ws.id}/review`} className="text-[13px] text-warning underline">Needs review</Link>}
          {t.campaign && <Link to={`/app/w/${ws.id}/campaigns/${t.campaign.id}`} className="text-[13px] text-accent hover:underline">{t.campaign.name}</Link>}
          {t.contact && <Link to={`/app/w/${ws.id}/contacts/${t.contact.id}`} className="text-[13px] text-accent hover:underline">Contact record</Link>}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select aria-label="Assignee" className={cn(controlStyles, "h-8 w-auto")} disabled={!canWrite || assign.isPending}
            value={t.assignee?.id ?? ""} onChange={(e) => assign.mutate(e.target.value || null)}>
            <option value="">Unassigned</option>
            {t.assignee && !members.data?.members.some((m) => m.user_id === t.assignee?.id) && <option value={t.assignee.id}>{t.assignee.name}</option>}
            {members.data?.members.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}
          </select>
          <Menu trigger={<Button size="sm" permission="inbox.write">Snooze</Button>}>
            {snoozePresets().map((p) => <MenuItem key={p.label} onSelect={() => snooze.mutate(p.until)}>{p.label}</MenuItem>)}
            {t.snoozed_until && <MenuItem onSelect={() => snooze.mutate(null)}>Unsnooze</MenuItem>}
          </Menu>
          <CustomSnooze onPick={(d) => snooze.mutateAsync(d)} />
          {t.contact && (
            <>
              <LogNote contactId={t.contact.id} />
              <ConfirmDialog danger title={`Unsubscribe ${t.contact.email}?`} confirmLabel="Unsubscribe"
                consequence={<p>They are added to the suppression list and removed from every sequence. This is permanent.</p>}
                trigger={<Button size="sm" variant="ghost" permission="compliance.manage">Unsubscribe</Button>}
                onConfirm={async () => {
                  await api.post(wsPath(ws.id, `contacts/${t.contact!.id}/unsubscribe`), {});
                  toast.success("Unsubscribed");
                  await refresh();
                }} />
            </>
          )}
          {t.snoozed_until && new Date(t.snoozed_until) > new Date() && <span className="text-[13px] text-muted">Snoozed until {formatDateTime(t.snoozed_until)}</span>}
        </div>
      </header>
      <ol className="flex flex-col gap-3 p-4" aria-label="Messages">
        {t.messages.map((m) => (
          <li key={m.id} className={cn("rounded-panel border p-4", m.direction === "out" ? "border-line bg-paper sm:ml-8" : "border-line border-l-[3px] border-l-accent bg-surface sm:mr-8")}>
            <p className="flex flex-wrap justify-between gap-2 text-[13px] text-muted">
              <span className="break-all">{m.direction === "out" ? `You, to ${m.to_emails.join(", ")}` : m.from_email}</span>
              <time dateTime={m.received_at}>{formatDateTime(m.received_at)}</time>
            </p>
            <p className="mt-2 whitespace-pre-wrap break-words">{m.body_text}</p>
          </li>
        ))}
      </ol>
      <Composer threadId={threadId} onSent={refresh} canReply={t.messages.some((m) => m.direction === "in")} />
    </article>
  );
}

export function Composer({ threadId, onSent, canReply }: { threadId: string; onSent: () => unknown; canReply: boolean }) {
  const ws = useWorkspace();
  const canned = useCanned();
  const [body, setBody] = useState("");
  // One key per draft: a retry of the same draft can never send twice.
  const draftKey = useRef(newKey());
  const send = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, `threads/${threadId}/reply`), { body, idempotency_key: draftKey.current }),
    onSuccess: () => {
      toast.success("Reply queued", "It appears in the conversation once sent.");
      setBody("");
      draftKey.current = newKey();
      setTimeout(() => void onSent(), 1500);
    },
  });
  const draft = useMutation({
    mutationFn: () => api.post<{ body: string; model: string; sandbox: boolean }>(wsPath(ws.id, `threads/${threadId}/draft-reply`), {}),
    onSuccess: (r) => {
      // Never overwrite what the person typed.
      setBody((b) => (b.trim() ? `${b}\n\n${r.body}` : r.body));
      draftKey.current = newKey();
    },
  });
  if (!canReply) return <p className="border-t border-line p-4 text-muted">There is no incoming message to reply to yet.</p>;
  return (
    <form className="flex flex-col gap-3 border-t border-line p-4" onSubmit={(e: FormEvent) => { e.preventDefault(); if (body.trim()) send.mutate(); }}>
      <TextareaField label="Your reply" rows={5} maxLength={10000} value={body}
        onChange={(e) => { setBody(e.target.value); draftKey.current = newKey(); }} />
      {draft.data && (
        <p role="status" className="text-[13px] text-muted">
          {draft.data.sandbox ? "Draft from the built-in templates, not an AI model." : `Draft written by ${draft.data.model}.`} Check and edit it. Nothing is sent until you press Send reply.
        </p>
      )}
      <FormError message={send.error ? errorMessage(send.error) : draft.error ? errorMessage(draft.error) : undefined} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" permission="inbox.write" loading={send.isPending}
          disabledReason={!body.trim() ? "Write a reply first." : undefined}>Send reply</Button>
        <Button permission="inbox.write" loading={draft.isPending} onClick={() => draft.mutate()}>Draft a reply</Button>
        <Menu trigger={<Button permission="inbox.write">Insert saved reply</Button>}>
          {canned.data?.data.length
            ? canned.data.data.map((c) => <MenuItem key={c.id} onSelect={() => { setBody((b) => (b ? `${b}\n\n${c.body}` : c.body)); draftKey.current = newKey(); }}>{c.name}</MenuItem>)
            : <MenuItem disabled>No saved replies yet</MenuItem>}
        </Menu>
      </div>
    </form>
  );
}

function CustomSnooze({ onPick }: { onPick: (d: Date) => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  return (
    <Dialog open={open} onOpenChange={setOpen} title="Snooze until" trigger={<Button size="sm" variant="ghost" permission="inbox.write">Pick time</Button>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => {
        e.preventDefault();
        void onPick(new Date(value)).then(() => setOpen(false)).catch(() => undefined);
      }}>
        <TextField label="Date and time" type="datetime-local" required value={value} onChange={(e) => setValue(e.target.value)} />
        <Button type="submit" variant="primary" disabled={!value}>Snooze</Button>
      </form>
    </Dialog>
  );
}

function LogNote({ contactId }: { contactId: string }) {
  const ws = useWorkspace();
  const [note, setNote] = useState("");
  const [channel, setChannel] = useState("email");
  return (
    <ConfirmDialog title="Add a note to the contact" confirmLabel="Save note"
      consequence={
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1.5 font-medium">Channel
            <select className={cn(controlStyles, "h-9 font-normal")} value={channel} onChange={(e) => setChannel(e.target.value)}>
              {["email", "call", "linkedin", "sms"].map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
            </select>
          </label>
          <TextareaField label="Note" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        </div>
      }
      trigger={<Button size="sm" variant="ghost" permission="channels.write">Add note</Button>}
      onConfirm={async () => {
        if (!note.trim()) throw new Error("Write the note first.");
        await api.post(wsPath(ws.id, "channel-tasks/notes"), { contact_id: contactId, channel, note: note.trim() });
        setNote("");
        toast.success("Note saved");
      }} />
  );
}
