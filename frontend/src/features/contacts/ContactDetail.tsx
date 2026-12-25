import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, Dialog, ErrorState, FormError, LoadingBlock, PageHeader, Panel,
  SelectField, Tabs, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { EmailBadge, Facts, ProvenanceTable, Score } from "../prospecting/bits";
import { Timeline } from "../prospecting/Timeline";
import { personName, type Contact, type Provenance } from "../prospecting/types";
import { safeUrl, useCustomFields } from "../prospecting/utils";
import { ContactForm, LAWFUL_BASES } from "./ContactForm";

interface Consent {
  channel: string;
  status: "unknown" | "granted" | "denied" | "revoked";
  source: string;
  captured_at: string | null;
}

export default function ContactDetail() {
  const ws = useWorkspace();
  const { contactId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "contacts", contactId],
    queryFn: ({ signal }) => api.get<Contact & { provenance: Provenance[] }>(wsPath(ws.id, `contacts/${contactId}`), undefined, signal),
  });
  const fields = useCustomFields("contact").data ?? [];
  const [verifying, setVerifying] = useState(false);
  if (query.isPending) return <LoadingBlock rows={8} />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const c = query.data;
  const custom = (c.attributes.custom ?? {}) as Record<string, unknown>;
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id] });
  const verify = async () => {
    setVerifying(true);
    try {
      const r = await api.post<{ status: string; detail: string }>(wsPath(ws.id, "enrichment/verify"), { email: c.email });
      toast.info(`Email check: ${r.status}`, r.detail);
      await refresh();
    } catch (e) {
      toast.error("Email not checked", errorMessage(e));
    } finally {
      setVerifying(false);
    }
  };
  return (
    <>
      <PageHeader title={personName(c)} back={{ to: `${base}/contacts`, label: "Contacts" }}
        description={<>{c.job_title}{c.company && <>{c.job_title ? " at " : ""}<Link to={`${base}/companies/${c.company.id}`} className="text-accent hover:underline">{c.company.name}</Link></>}</>}
        actions={<>
          {c.email && <Button permission="enrichment.run" loading={verifying} onClick={() => void verify()}>Check email</Button>}
          <ContactForm contact={c} trigger={<Button permission="leads.write">Edit</Button>} onSaved={refresh} />
          <ConfirmDialog danger title={`Delete ${personName(c)}?`} confirmLabel="Delete contact"
            consequence={<p>The contact, their leads and list memberships are removed. This cannot be undone.</p>}
            trigger={<Button variant="ghost" permission="leads.delete">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `contacts/${c.id}`));
              toast.success("Contact deleted");
              await refresh();
              await navigate(`${base}/contacts`);
            }} />
        </>} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0">
          <Tabs label="Contact sections" tabs={[
            { value: "details", label: "Details", content: (
              <Panel>
                <Facts items={[
                  ["Email", c.email ? <span className="inline-flex flex-wrap items-center gap-2">{c.email}<EmailBadge status={c.email_status} /></span> : ""],
                  ["Phone", c.phone], ["Seniority", c.seniority && humanize(c.seniority)],
                  ["LinkedIn", safeUrl(c.linkedin_url) ? <a className="text-accent hover:underline" href={safeUrl(c.linkedin_url)} target="_blank" rel="noreferrer noopener">{c.linkedin_url}</a> : ""],
                  ["Data quality", <Score key="q" value={c.quality_score} label="Data quality" />],
                  ["Lawful basis", LAWFUL_BASES.find((b) => b.value === c.lawful_basis)?.label ?? ""],
                  ["Source of details", c.consent_source], ["Last updated", formatDateTime(c.updated_at)],
                  ...fields.map((d) => [d.label, custom[d.key] === undefined ? "" : String(custom[d.key])] as const),
                ]} />
              </Panel>
            ) },
            { value: "consent", label: "Consent", content: <ConsentPanel contactId={c.id} /> },
            { value: "sources", label: "Sources", content: <Panel title="Where the data came from"><ProvenanceTable rows={c.provenance} /></Panel> },
          ]} />
        </div>
        <Panel title="Timeline"><Timeline entity="contact" id={c.id} /></Panel>
      </div>
    </>
  );
}

function ConsentPanel({ contactId }: { contactId: string }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const key = ["ws", ws.id, "contacts", contactId, "consent"];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<Consent[]>(wsPath(ws.id, `contacts/${contactId}/consent`), undefined, signal),
  });
  const [editing, setEditing] = useState<string>();
  const [status, setStatus] = useState("granted");
  const [source, setSource] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  if (query.isPending) return <LoadingBlock />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const tone = { granted: "success", denied: "danger", revoked: "danger", unknown: "neutral" } as const;
  return (
    <Panel title="Permission to contact, by channel" description="Each change is recorded in the audit log." flush>
      <ul>
        {query.data.map((r) => (
          <li key={r.channel} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 last:border-0">
            <span className="w-24 font-medium">{r.channel === "sms" ? "SMS" : humanize(r.channel)}</span>
            <Badge tone={tone[r.status]}>{humanize(r.status)}</Badge>
            <span className="min-w-0 flex-1 text-[13px] text-muted">{r.source && `${r.source} · ${formatDateTime(r.captured_at)}`}</span>
            <Button size="sm" permission="channels.write" onClick={() => {
              setEditing(r.channel);
              setStatus(r.status === "unknown" ? "granted" : r.status);
              setSource("");
              setError(undefined);
            }}>Change</Button>
          </li>
        ))}
      </ul>
      <Dialog open={Boolean(editing)} onOpenChange={(v) => !v && setEditing(undefined)} title={`Consent for ${editing}`}>
        <form className="flex flex-col gap-4" onSubmit={async (e) => {
          e.preventDefault();
          if (status === "granted" && !source.trim()) return setError("Record where this consent came from.");
          setBusy(true);
          try {
            await api.post(wsPath(ws.id, `contacts/${contactId}/consent`), { channel: editing, status, source });
            toast.success("Consent recorded");
            setEditing(undefined);
            await qc.invalidateQueries({ queryKey: key });
          } catch (err) {
            setError(errorMessage(err));
          } finally {
            setBusy(false);
          }
        }}>
          <FormError message={error} />
          <SelectField label="Status" value={status} onChange={(e) => setStatus(e.target.value)}
            options={[{ value: "granted", label: "Granted" }, { value: "denied", label: "Denied" }, { value: "revoked", label: "Revoked" }]} />
          <TextField label="Source" hint="For example: web form on 3 December" value={source} maxLength={200}
            onChange={(e) => setSource(e.target.value)} />
          <Button type="submit" variant="primary" loading={busy}>Record consent</Button>
        </form>
      </Dialog>
    </Panel>
  );
}
