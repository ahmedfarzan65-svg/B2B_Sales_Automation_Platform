import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CircleAlert, CircleHelp, Copy, CircleCheck } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, EmptyState, ErrorState, FormError, LoadingBlock, PageHeader, Panel, TextField, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import type { Domain } from "./types";

const EXPLAIN = {
  spf: "Lists the servers allowed to send for your domain.",
  dkim: "Signs each message so receivers can tell it was not altered.",
  dmarc: "Tells receivers what to do when the first two checks fail.",
} as const;

export default function Domains() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canManage = useCan("mailboxes.manage");
  const key = ["ws", ws.id, "domains"];
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => api.list<Domain>(wsPath(ws.id, "domains"), { page_size: 200 }, signal) });
  const [domain, setDomain] = useState("");
  const [selector, setSelector] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const add = useMutation({
    mutationFn: async () => {
      const row = await api.post<Domain>(wsPath(ws.id, "domains"), { domain: domain.trim(), dkim_selector: selector.trim() });
      await api.post(wsPath(ws.id, `domains/${row.id}/check`), {});
    },
    onSuccess: () => { setDomain(""); setSelector(""); toast.success("Domain added and checked"); },
    onSettled: refresh,
  });
  const check = useMutation({
    mutationFn: (id: string) => api.post(wsPath(ws.id, `domains/${id}/check`), {}),
    onSuccess: () => toast.success("Records checked"),
    onError: (e) => toast.error("Check failed", errorMessage(e)),
    onSettled: refresh,
  });

  return (
    <>
      <PageHeader title="Sending domains" description="Publish these DNS records so inbox providers trust your mail." />
      {canManage && (
        <form className="mb-6 flex flex-wrap items-start gap-3 rounded-panel border border-line bg-surface p-4"
          onSubmit={(e: FormEvent) => { e.preventDefault(); if (domain.trim()) add.mutate(); }}>
          <TextField className="min-w-0 flex-1 basis-60" label="Domain" hint="For example yourcompany.com" value={domain} onChange={(e) => setDomain(e.target.value)} />
          <TextField className="min-w-0 basis-44" label="DKIM selector (optional)" hint="From your mail provider" value={selector} onChange={(e) => setSelector(e.target.value)} />
          <Button type="submit" variant="primary" className="mt-6.5" loading={add.isPending}>Add and check</Button>
          <div className="basis-full"><FormError message={add.error ? errorMessage(add.error) : undefined} /></div>
        </form>
      )}
      {query.isPending ? <LoadingBlock label="Loading domains" />
        : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.data.length === 0 ? (
            <Panel><EmptyState className="p-0" title="No domains yet" description={canManage ? "Add the domain of your sending mailbox above." : "Ask an admin to add your sending domain."} /></Panel>
          ) : (
            <div className="flex flex-col gap-6">
              {query.data.data.map((d) => (
                <DomainPanel key={d.id} d={d} busy={check.isPending && check.variables === d.id} onCheck={() => check.mutate(d.id)}
                  onDeleted={refresh} />
              ))}
            </div>
          )}
    </>
  );
}

function StatusIcon({ status }: { status: string }) {
  const Icon = status === "pass" ? CircleCheck : status === "fail" ? CircleAlert : CircleHelp;
  return <Icon aria-hidden className={cn("size-5 shrink-0", status === "pass" ? "text-success" : status === "fail" ? "text-danger" : "text-muted")} />;
}

function DomainPanel({ d, busy, onCheck, onDeleted }: { d: Domain; busy: boolean; onCheck: () => void; onDeleted: () => unknown }) {
  const ws = useWorkspace();
  const statuses = { spf: d.spf_status, dkim: d.dkim_status, dmarc: d.dmarc_status };
  const passed = Object.values(statuses).filter((s) => s === "pass").length;
  return (
    <Panel flush title={d.domain} description={`${passed} of 3 checks pass · ${d.last_checked_at ? `checked ${formatDateTime(d.last_checked_at)}` : "not checked yet"}`}
      actions={
        <span className="flex flex-wrap gap-2">
          <Button size="sm" permission="mailboxes.manage" loading={busy} onClick={onCheck}>Check again</Button>
          <ConfirmDialog danger title={`Remove ${d.domain}?`} confirmLabel="Remove domain" consequence={<p>Its checks are deleted. Your DNS is not changed.</p>}
            trigger={<Button size="sm" variant="ghost" permission="mailboxes.manage">Remove</Button>}
            onConfirm={async () => { await api.delete(wsPath(ws.id, `domains/${d.id}`)); toast.success("Domain removed"); await onDeleted(); }} />
        </span>
      }>
      <div className="flex gap-1 px-5 pt-4" aria-hidden>
        {Object.entries(statuses).map(([k, s]) => <span key={k} className={cn("h-1.5 flex-1 rounded-full", s === "pass" ? "bg-success" : s === "fail" ? "bg-danger" : "bg-line-strong")} />)}
      </div>
      <ol className="divide-y divide-line">
        {(["spf", "dkim", "dmarc"] as const).map((k, i) => {
          const r = d.records[k];
          return (
            <li key={k} className="flex gap-3 px-5 py-4">
              <StatusIcon status={statuses[k]} />
              <div className="min-w-0 flex-1">
                <h3 className="flex flex-wrap items-center gap-2 text-[15px]">{i + 1}. {k.toUpperCase()}
                  <Badge tone={statuses[k] === "pass" ? "success" : statuses[k] === "fail" ? "danger" : "neutral"}>{statuses[k] === "pass" ? "Passes" : statuses[k] === "fail" ? "Fails" : "Unknown"}</Badge>
                </h3>
                <p className="text-[13px] text-muted">{EXPLAIN[k]}</p>
                {r ? (
                  <>
                    <p className="mt-1.5">{r.message}</p>
                    {statuses[k] !== "pass" && r.recommended && (
                      <dl className="mt-2 grid gap-2 sm:grid-cols-[5rem_minmax(0,1fr)]">
                        <dt className="text-muted">Type</dt><dd>{r.type}</dd>
                        <dt className="text-muted">Host</dt><dd><CopyValue label={`${k.toUpperCase()} host`} value={r.host} /></dd>
                        <dt className="text-muted">Value</dt><dd><CopyValue label={`${k.toUpperCase()} value`} value={r.recommended} /></dd>
                      </dl>
                    )}
                    {r.found.length > 0 && <p className="mt-2 break-all text-[13px] text-muted">Found now: {r.found.join(" · ")}</p>}
                  </>
                ) : <p className="mt-1.5 text-muted">Run a check to see the records to publish.</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </Panel>
  );
}

export function CopyValue({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className="flex items-start gap-2">
      <code className="min-w-0 flex-1 break-all rounded-control border border-line bg-paper px-2 py-1 text-[13px]">{value}</code>
      <Button size="sm" aria-label={`Copy ${label}`} onClick={() => {
        navigator.clipboard.writeText(value).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }, () => toast.error("Could not copy", "Select the text and copy it by hand."));
      }}>
        {copied ? <Check /> : <Copy />}{copied ? "Copied" : "Copy"}
      </Button>
    </span>
  );
}
