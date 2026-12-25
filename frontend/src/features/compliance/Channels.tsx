import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, Dialog, EmptyState, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { contactName, ContactPicker, type PickContact } from "../templates/ContactPicker";

interface Consent { channel: "email" | "sms" | "linkedin" | "call"; status: "granted" | "denied" | "revoked" | "unknown"; source: string; captured_at: string | null; revoked_at: string | null }
interface LogRow { channel: string; direction: string; status: string; summary: string; at: string | null }

export default function Channels() {
  const ws = useWorkspace();
  const [search] = useSearchParams();
  const [contact, setContact] = useState<PickContact | null>(null);
  const preset = search.get("contact");
  const fromLink = useQuery({
    queryKey: ["ws", ws.id, "contacts", preset],
    queryFn: ({ signal }) => api.get<PickContact>(wsPath(ws.id, `contacts/${preset}`), undefined, signal),
    enabled: Boolean(preset),
  });
  const selected = contact ?? fromLink.data ?? null;
  return (
    <>
      <PageHeader title="Channels and consent" description="Who may be contacted how. SMS needs recorded consent; LinkedIn and calls stay manual tasks." />
      <div className="mb-6 max-w-xl"><ContactPicker value={selected} onChange={setContact} /></div>
      {selected ? <ContactChannels key={selected.id} contact={selected} /> : (
        <Panel><EmptyState className="p-0" title="Choose a contact" description="Search above to see consent, send an SMS or log activity." /></Panel>
      )}
    </>
  );
}

function ContactChannels({ contact }: { contact: PickContact }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const consentKey = ["ws", ws.id, "consent", contact.id];
  const logKey = ["ws", ws.id, "channel-log", contact.id];
  const consent = useQuery({ queryKey: consentKey, queryFn: ({ signal }) => api.get<Consent[]>(wsPath(ws.id, `contacts/${contact.id}/consent`), undefined, signal) });
  const log = useQuery({ queryKey: logKey, queryFn: ({ signal }) => api.get<LogRow[]>(wsPath(ws.id, `contacts/${contact.id}/channel-log`), undefined, signal) });
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: consentKey }), qc.invalidateQueries({ queryKey: logKey })]);
  const smsConsent = consent.data?.find((c) => c.channel === "sms")?.status === "granted";
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <div className="flex min-w-0 flex-col gap-6">
        <Panel flush title={`Consent for ${contactName(contact)}`}>
          {consent.isPending ? <div className="p-4"><LoadingBlock /></div> : consent.error ? <ErrorState error={consent.error} onRetry={() => void consent.refetch()} /> : (
            <ul className="divide-y divide-line">
              {consent.data.map((c) => (
                <li key={c.channel} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{c.channel === "sms" ? "SMS" : c.channel === "linkedin" ? "LinkedIn" : humanize(c.channel)}</span>
                    <span className="block text-[13px] text-muted">{c.source ? `${c.source} · ${formatDateTime(c.revoked_at ?? c.captured_at)}` : "No record yet"}</span>
                  </span>
                  <Badge tone={c.status === "granted" ? "success" : c.status === "unknown" ? "neutral" : "danger"}>{humanize(c.status)}</Badge>
                  <ConsentDialog contactId={contact.id} row={c} onSaved={refresh} />
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <SendSms contact={contact} consented={smsConsent} onSent={refresh} />
        <ManualActivity contactId={contact.id} />
      </div>
      <Panel flush title="Channel history">
        {log.isPending ? <div className="p-4"><LoadingBlock /></div> : log.error ? <ErrorState error={log.error} onRetry={() => void log.refetch()} />
          : log.data.length === 0 ? <EmptyState title="Nothing yet" description="Emails and SMS to this contact appear here." /> : (
            <ol className="max-h-[70vh] divide-y divide-line overflow-y-auto">
              {log.data.map((r, i) => (
                <li key={i} className="px-5 py-3">
                  <p className="flex flex-wrap justify-between gap-2 text-[13px] text-muted">
                    <span>{r.channel === "sms" ? "SMS" : "Email"} {r.direction === "in" ? "received" : "out"} · {humanize(r.status)}</span>
                    <span>{formatDateTime(r.at)}</span>
                  </p>
                  <p className="break-words">{r.summary}</p>
                </li>
              ))}
            </ol>
          )}
      </Panel>
    </div>
  );
}

function ConsentDialog({ contactId, row, onSaved }: { contactId: string; row: Consent; onSaved: () => unknown }) {
  const ws = useWorkspace();
  const [status, setStatus] = useState(row.status === "granted" ? "revoked" : "granted");
  const [source, setSource] = useState("");
  return (
    <ConfirmDialog title={`Record ${row.channel === "sms" ? "SMS" : row.channel} consent`} confirmLabel="Save consent"
      consequence={
        <div className="flex flex-col gap-3">
          <SelectField label="Decision" value={status} onChange={(e) => setStatus(e.target.value as Consent["status"])}
            options={[{ value: "granted", label: "Granted" }, { value: "denied", label: "Denied" }, { value: "revoked", label: "Revoked" }]} />
          <TextField label={status === "granted" ? "Where did it come from?" : "Note (optional)"} hint="For example: web form on 3 May" maxLength={200}
            value={source} onChange={(e) => setSource(e.target.value)} />
          <p className="text-[13px] text-muted">This is kept in the audit log.</p>
        </div>
      }
      trigger={<Button size="sm" permission="channels.write">Change</Button>}
      onConfirm={async () => {
        if (status === "granted" && !source.trim()) throw new Error("Record where this consent came from.");
        await api.post(wsPath(ws.id, `contacts/${contactId}/consent`), { channel: row.channel, status, source: source.trim() });
        toast.success("Consent saved");
        await onSaved();
      }} />
  );
}

function SendSms({ contact, consented, onSent }: { contact: PickContact; consented: boolean; onSent: () => unknown }) {
  const ws = useWorkspace();
  const [body, setBody] = useState("");
  const blocked = !contact.phone ? "This contact has no phone number." : !consented ? "Record SMS consent first." : null;
  return (
    <Panel title="Send an SMS" description={contact.phone || "No phone number on record"}>
      <div className="flex flex-col gap-3">
        <TextareaField label="Message" maxLength={1400} value={body} onChange={(e) => setBody(e.target.value)}
          hint="Your sender identity and an opt-out line are added. Messages wait for daytime hours." />
        {blocked && <p className="text-[13px] text-warning">{blocked}</p>}
        <div>
          <ConfirmDialog title="Send this SMS?" confirmLabel="Send SMS" consequence={<p className="whitespace-pre-wrap">{body}</p>} facts={[["To", contact.phone]]}
            trigger={<Button variant="primary" permission="channels.write" disabledReason={blocked ?? (!body.trim() ? "Write a message first." : undefined)}>Send SMS</Button>}
            onConfirm={async () => {
              await api.post(wsPath(ws.id, "sms/send"), { contact_id: contact.id, body: body.trim() });
              toast.success("SMS queued");
              setBody("");
              await onSent();
            }} />
        </div>
      </div>
    </Panel>
  );
}

function ManualActivity({ contactId }: { contactId: string }) {
  const ws = useWorkspace();
  const can = useCan("channels.write");
  const [channel, setChannel] = useState("linkedin");
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const task = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, "channel-tasks"), { contact_id: contactId, channel, title: title.trim() }),
    onSuccess: () => { toast.success("Task created"); setTitle(""); },
  });
  return (
    <Panel title="LinkedIn and calls" description="Create a task for a person, then note what happened."
      actions={<NoteDialog contactId={contactId} note={note} setNote={setNote} />}>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); if (title.trim()) task.mutate(); }}>
        <SelectField label="Channel" value={channel} onChange={(e) => setChannel(e.target.value)} disabled={!can}
          options={[{ value: "linkedin", label: "LinkedIn" }, { value: "call", label: "Call" }]} />
        <TextField className="min-w-0 flex-1 basis-48" label="Task" maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} disabled={!can} />
        <Button type="submit" permission="channels.write" loading={task.isPending}>Create task</Button>
        <div className="basis-full"><FormError message={task.error ? errorMessage(task.error) : undefined} /></div>
      </form>
    </Panel>
  );
}

function NoteDialog({ contactId, note, setNote }: { contactId: string; note: string; setNote: (v: string) => void }) {
  const ws = useWorkspace();
  const [channel, setChannel] = useState("call");
  const [open, setOpen] = useState(false);
  const save = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, "channel-tasks/notes"), { contact_id: contactId, channel, note: note.trim() }),
    onSuccess: () => { toast.success("Note saved"); setNote(""); setOpen(false); },
  });
  return (
    <Dialog open={open} onOpenChange={setOpen} title="Log what happened" trigger={<Button size="sm" permission="channels.write">Add note</Button>}>
      <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <SelectField label="Channel" value={channel} onChange={(e) => setChannel(e.target.value)}
          options={["call", "linkedin", "sms", "email"].map((v) => ({ value: v, label: v === "sms" ? "SMS" : humanize(v) }))} />
        <TextareaField label="Note" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        <FormError message={save.error ? errorMessage(save.error) : undefined} />
        <Button type="submit" variant="primary" loading={save.isPending} disabled={!note.trim()}>Save note</Button>
      </form>
    </Dialog>
  );
}
