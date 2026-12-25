import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, CheckboxField, ConfirmDialog, Dialog, Drawer, EmptyState, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SwitchField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { SecretDialog } from "./SecretDialog";

interface Endpoint { id: string; url: string; event_types: string[]; active: boolean; created_at: string }
interface Delivery { id: string; event_type: string; status: string; attempts: number; response_status: number | null; created_at: string }

const EVENTS = ["lead.created", "email.replied", "deal.stage_changed"];

export default function Webhooks() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [secret, setSecret] = useState<string | null>(null);
  const key = ["ws", ws.id, "webhooks"];
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => api.list<Endpoint>(wsPath(ws.id, "webhooks"), { page_size: 50 }, signal) });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const add = <EndpointDialog onSaved={(s) => { if (s) setSecret(s); void refresh(); }} trigger={<Button variant="primary">Add webhook</Button>} />;
  const act = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onError: (e) => toast.error("Not done", errorMessage(e)),
    onSettled: refresh,
  });

  return (
    <>
      <PageHeader title="Webhooks and CRM" description="Signed HTTPS calls when leads are created, replies arrive or deals move." actions={add} />
      <div className="flex flex-col gap-5">
        <Panel flush title="Endpoints">
          {query.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
            : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
            : query.data.data.length === 0 ? <EmptyState title="No webhooks" description="Add an endpoint to push events into your own systems, Zapier or n8n." action={add} />
            : (
              <ul>
                {query.data.data.map((e) => (
                  <li key={e.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-5 py-3 last:border-0">
                    <div className="min-w-0 flex-1 basis-72">
                      <p className="break-all font-medium">{e.url}</p>
                      <p className="text-[13px] text-muted">{e.event_types.join(", ")}</p>
                    </div>
                    <SwitchField label="Active" checked={e.active}
                      onCheckedChange={(v) => act.mutate(() => api.patch(wsPath(ws.id, `webhooks/${e.id}`), { active: v }))} />
                    <div className="flex flex-wrap gap-1">
                      <Button size="sm" onClick={() => act.mutate(async () => {
                        const r = await api.post<{ delivered: boolean; response_status: number | null }>(wsPath(ws.id, "webhook-endpoints/test"), { endpoint_id: e.id });
                        const detail = r.response_status ? `HTTP ${r.response_status}` : "Endpoint unreachable";
                        if (r.delivered) toast.success("Test delivered", detail);
                        else toast.error("Test not delivered", detail);
                      })}>Send test</Button>
                      <Deliveries endpoint={e} />
                      <EndpointDialog endpoint={e} onSaved={() => void refresh()} trigger={<Button size="sm" variant="ghost">Events</Button>} />
                      <ConfirmDialog title="Rotate the signing secret?" confirmLabel="Rotate secret" consequence={<p>Signatures made with the old secret stop verifying at once.</p>}
                        trigger={<Button size="sm" variant="ghost">Rotate secret</Button>}
                        onConfirm={async () => setSecret((await api.post<{ secret: string }>(wsPath(ws.id, `webhooks/${e.id}/rotate-secret`))).secret)} />
                      <ConfirmDialog danger title="Delete this webhook?" confirmLabel="Delete webhook" consequence={<p>{e.url} stops receiving events. Its delivery history is removed.</p>}
                        trigger={<Button size="sm" variant="ghost">Delete</Button>}
                        onConfirm={async () => {
                          await api.delete(wsPath(ws.id, `webhooks/${e.id}`));
                          await refresh();
                        }} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          <p className="border-t border-line px-5 py-3 text-[13px] text-muted">
            Verify X-PF-Signature as HMAC-SHA256 of &quot;timestamp.body&quot; with your secret, and de-duplicate on X-PF-Event-Id.
          </p>
        </Panel>
        <HubSpot />
      </div>
      <SecretDialog secret={secret} title="Webhook signing secret" onClose={() => setSecret(null)} />
    </>
  );
}

function EndpointDialog({ endpoint, trigger, onSaved }: { endpoint?: Endpoint; trigger: ReactElement; onSaved: (secret?: string) => void }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [events, setEvents] = useState<string[]>([]);
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: async () => {
      if (endpoint) {
        await api.patch(wsPath(ws.id, `webhooks/${endpoint.id}`), { event_types: events });
        return undefined;
      }
      return (await api.post<{ secret: string }>(wsPath(ws.id, "webhooks"), { url: url.trim(), event_types: events })).secret;
    },
    onSuccess: (secret) => { setOpen(false); onSaved(secret); },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!endpoint && !/^https?:\/\//i.test(url.trim())) return setProblem("Enter a full public URL starting with https://.");
    if (!events.length) return setProblem("Choose at least one event.");
    setProblem(undefined);
    save.mutate();
  };
  return (
    <Dialog open={open} trigger={trigger} title={endpoint ? "Choose events" : "New webhook"}
      onOpenChange={(v) => { setOpen(v); if (v) { setUrl(""); setEvents(endpoint?.event_types ?? []); setProblem(undefined); save.reset(); } }}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={problem ?? (save.isError ? errorMessage(save.error) : undefined)} />
        {!endpoint && <TextField label="Endpoint URL" type="url" maxLength={500} value={url} onChange={(e) => setUrl(e.target.value)} hint="Private and local addresses are refused." />}
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 font-medium">Events</legend>
          {EVENTS.map((ev) => (
            <CheckboxField key={ev} label={ev} checked={events.includes(ev)} onCheckedChange={(v) => setEvents((l) => (v === true ? [...l, ev] : l.filter((x) => x !== ev)))} />
          ))}
        </fieldset>
        <Button type="submit" variant="primary" loading={save.isPending}>{endpoint ? "Save events" : "Add webhook"}</Button>
      </form>
    </Dialog>
  );
}

function Deliveries({ endpoint }: { endpoint: Endpoint }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const key = ["ws", ws.id, "deliveries", endpoint.id];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.list<Delivery>(wsPath(ws.id, `webhooks/${endpoint.id}/deliveries`), { page_size: 50 }, signal),
    enabled: open,
  });
  const redeliver = useMutation({
    mutationFn: (id: string) => api.post(wsPath(ws.id, `webhook-deliveries/${id}/redeliver`)),
    onSuccess: () => toast.success("Queued again"),
    onError: (e) => toast.error("Not queued", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: key }),
  });
  return (
    <Drawer open={open} onOpenChange={setOpen} title="Recent deliveries" description={endpoint.url} trigger={<Button size="sm" variant="ghost">Deliveries</Button>}>
      {query.isPending ? <LoadingBlock rows={4} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.data.length === 0 ? <EmptyState title="Nothing sent yet" description="Deliveries appear when a subscribed event happens. Send test does not record one." />
        : (
          <ul className="divide-y divide-line">
            {query.data.data.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-3 py-2">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{d.event_type}</p>
                  <p className="text-[13px] text-muted">{formatDateTime(d.created_at)}, {d.attempts} attempts, {d.response_status ? `HTTP ${d.response_status}` : "no response"}</p>
                </div>
                <Badge tone={d.status === "delivered" ? "success" : d.status === "failed" ? "danger" : "warning"}>{humanize(d.status)}</Badge>
                {d.status === "failed" && <Button size="sm" loading={redeliver.isPending} onClick={() => redeliver.mutate(d.id)}>Redeliver</Button>}
              </li>
            ))}
          </ul>
        )}
    </Drawer>
  );
}

function HubSpot() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const key = ["ws", ws.id, "hubspot"];
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => api.get<{ mode: string; last_sync: { at: string; contacts?: number; deals?: number; errors?: string[] } | null }>(wsPath(ws.id, "integrations/hubspot"), undefined, signal) });
  return (
    <Panel title="HubSpot sync" actions={query.data && (
      <ConfirmDialog title="Sync with HubSpot now?" confirmLabel="Start sync"
        consequence={<p>{query.data.mode === "sandbox" ? "No HubSpot credential is connected, so this is a sandbox run. Nothing leaves ProspectFlow." : "Records are written to your HubSpot account."}</p>}
        trigger={<Button permission="integrations.manage">Sync now</Button>}
        onConfirm={async () => {
          await api.post(wsPath(ws.id, "integrations/hubspot"));
          toast.success("Sync finished");
          await qc.invalidateQueries({ queryKey: key });
        }} />
    )}>
      {query.isPending ? <LoadingBlock rows={2} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : (
          <>
            <p><Badge tone={query.data.mode === "sandbox" ? "warning" : "success"}>{query.data.mode === "sandbox" ? "Sandbox" : "Live"}</Badge></p>
            <p className="mt-2 break-words text-muted">
              {query.data.last_sync
                ? `Last sync ${formatDateTime(query.data.last_sync.at)}: ${query.data.last_sync.contacts ?? 0} contacts, ${query.data.last_sync.deals ?? 0} deals.`
                : "Never synced."}
            </p>
            {query.data.last_sync?.errors?.map((err) => <p key={err} role="alert" className="text-danger">{err}</p>)}
          </>
        )}
    </Panel>
  );
}
