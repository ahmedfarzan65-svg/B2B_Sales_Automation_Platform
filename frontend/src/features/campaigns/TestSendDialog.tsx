import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { useUser } from "@/auth/session";
import { useWorkspace } from "@/auth/workspace";
import { Button, CheckboxField, Dialog, FormError, SelectField } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { humanize } from "@/lib/format";
import type { MailboxOption } from "./types";

/** Sends one rendered step to team addresses only (FR-SEQ-11). The server refuses anyone else. */
export function TestSendDialog({ mailboxes, subject, body, contactId }: {
  mailboxes: MailboxOption[];
  subject: string;
  body: string;
  contactId?: string;
}) {
  const ws = useWorkspace();
  const me = useUser();
  const [open, setOpen] = useState(false);
  const [mailbox, setMailbox] = useState("");
  const [chosen, setChosen] = useState<string[]>([me.email]);
  const members = useQuery({
    queryKey: ["ws", ws.id, "members"],
    queryFn: ({ signal }) => api.get<{ members: { email: string }[] }>(wsPath(ws.id, "members"), undefined, signal),
    enabled: open,
  });
  const addresses = [...new Set([me.email, ...(members.data?.members.map((m) => m.email) ?? []), ...mailboxes.map((m) => m.email)])];
  const mailboxId = mailbox || mailboxes[0]?.id || "";
  const send = useMutation({
    mutationFn: () => api.post<{ results: { email: string; status: string; reason: string }[] }>(
      wsPath(ws.id, "campaigns/test-send"),
      { mailbox_id: mailboxId, recipients: chosen, subject: subject || "(no subject)", body, ...(contactId ? { contact_id: contactId } : {}) }),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); send.mutate(); };
  const sandbox = mailboxes.find((m) => m.id === mailboxId)?.provider === "sandbox";
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) send.reset(); }} title="Send a test"
      description="Only your team and your own mailboxes can receive tests."
      trigger={<Button permission="campaigns.send" disabledReason={!mailboxes.length ? "Choose an active mailbox first." : !body ? "The first email has no message text." : undefined}>Send test</Button>}>
      <form className="flex flex-col gap-4" onSubmit={submit}>
        <SelectField label="From mailbox" value={mailboxId} onChange={(e) => setMailbox(e.target.value)}
          hint={sandbox ? "Sandbox mailbox: the message is recorded, not delivered." : undefined}
          options={mailboxes.map((m) => ({ value: m.id, label: m.email }))} />
        <fieldset className="flex max-h-48 flex-col gap-2 overflow-y-auto">
          <legend className="mb-1.5 font-medium">Recipients (up to 5)</legend>
          {addresses.map((a) => (
            <CheckboxField key={a} label={<span className="break-all">{a}</span>} checked={chosen.includes(a)}
              disabled={!chosen.includes(a) && chosen.length >= 5}
              onCheckedChange={(v) => setChosen((c) => (v === true ? [...c, a] : c.filter((x) => x !== a)))} />
          ))}
        </fieldset>
        <FormError message={send.error ? errorMessage(send.error) : undefined} />
        {send.data && (
          <ul role="status" className="rounded-control border border-line bg-paper px-3 py-2">
            {send.data.results.map((r) => <li key={r.email} className="break-all">{r.email}: {humanize(r.status)}{r.reason ? ` (${humanize(r.reason)})` : ""}</li>)}
          </ul>
        )}
        <Button type="submit" variant="primary" loading={send.isPending} disabled={!chosen.length}>Send test email</Button>
      </form>
    </Dialog>
  );
}
