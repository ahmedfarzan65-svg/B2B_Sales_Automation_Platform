import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import {
  Badge, Button, ConfirmDialog, EmptyState, ErrorState, FormError, LoadingBlock, PageHeader, Panel, Tabs, TextField, toast,
} from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { formatDate, humanize } from "@/lib/format";
import { useAdminReason } from "./shared";

interface AbuseFlag { id: string; workspace_id: string; workspace_name: string; kind: string; detail: unknown; status: string; created_at: string }
interface Block { id: string; domain: string; reason: string; created_at: string }

export default function Abuse() {
  return (
    <>
      <PageHeader title="Abuse and domain blocks" description="Review flagged sending and block domains for every workspace." />
      <Tabs label="Abuse section" tabs={[
        { value: "flags", label: "Flags to review", content: <Flags /> },
        { value: "domains", label: "Blocked domains", content: <Domains /> },
      ]} />
    </>
  );
}

function Flags() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ["platform", "abuse"], queryFn: ({ signal }) => api.get<AbuseFlag[]>("/platform/abuse-flags", { status: "all" }, signal) });
  const review = useMutation({
    mutationFn: ({ flag, status }: { flag: AbuseFlag; status: string }) => api.patch(`/platform/abuse-flags/${flag.id}`, { workspace_id: flag.workspace_id, status }),
    onSuccess: () => toast.success("Review saved"),
    onError: (e) => toast.error("Review not saved", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["platform", "abuse"] }),
  });
  return (
    <Panel flush className="max-w-4xl">
      {query.isPending ? <div className="p-5"><LoadingBlock rows={4} /></div>
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.length === 0 ? <EmptyState title="No abuse flags" description="Flags appear when sending looks harmful. Block a domain from the other tab if you need to act first." />
        : (
          <ul>
            {query.data.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3 last:border-0">
                <div className="min-w-0 flex-1 basis-72">
                  <p className="font-medium">{f.workspace_name}: {humanize(f.kind)}</p>
                  <p className="break-words text-muted">{typeof f.detail === "string" ? f.detail : JSON.stringify(f.detail)}</p>
                  <p className="text-[13px] text-muted">{formatDate(f.created_at)}</p>
                </div>
                <Badge tone={f.status === "open" ? "warning" : "neutral"}>{humanize(f.status)}</Badge>
                {f.status === "open" ? (
                  <>
                    <Button size="sm" disabled={review.isPending} onClick={() => review.mutate({ flag: f, status: "cleared" })}>Clear</Button>
                    <Button size="sm" disabled={review.isPending} onClick={() => review.mutate({ flag: f, status: "actioned" })}>Mark actioned</Button>
                  </>
                ) : <Button size="sm" variant="ghost" disabled={review.isPending} onClick={() => review.mutate({ flag: f, status: "open" })}>Reopen</Button>}
              </li>
            ))}
          </ul>
        )}
    </Panel>
  );
}

function Domains() {
  const qc = useQueryClient();
  const blocked = useAdminReason();
  const [domain, setDomain] = useState("");
  const [reason, setReason] = useState("");
  const query = useQuery({ queryKey: ["platform", "domain-blocks"], queryFn: ({ signal }) => api.get<Block[]>("/platform/domain-blocks", undefined, signal) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["platform", "domain-blocks"] });
  const add = useMutation({
    mutationFn: () => api.post("/platform/domain-blocks", { domain: domain.trim().toLowerCase(), reason }),
    onSuccess: () => { toast.success("Domain blocked"); setDomain(""); setReason(""); void refresh(); },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (domain.trim()) add.mutate();
  };
  return (
    <div className="flex max-w-3xl flex-col gap-4">
      <Panel title="Block a domain" description="No workspace can email addresses at a blocked domain.">
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <div className="w-full"><FormError message={add.isError ? errorMessage(add.error) : undefined} /></div>
          <TextField className="flex-1 basis-48" label="Domain" placeholder="example.com" value={domain} onChange={(e) => setDomain(e.target.value)} />
          <TextField className="flex-1 basis-48" label="Reason" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
          <Button type="submit" variant="primary" loading={add.isPending} disabled={!domain.trim()} disabledReason={blocked}>Block domain</Button>
        </form>
      </Panel>
      <Panel flush>
        {query.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
          : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.length === 0 ? <EmptyState title="No blocked domains" description="Use the form above to block one." />
          : (
            <ul>
              {query.data.map((b) => (
                <li key={b.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-2.5 last:border-0">
                  <span className="min-w-0 flex-1 basis-48 break-all font-medium">{b.domain}</span>
                  <span className="text-muted">{b.reason || "No reason given"}, {formatDate(b.created_at)}</span>
                  <ConfirmDialog title={`Unblock ${b.domain}?`} confirmLabel="Unblock domain" consequence={<p>Workspaces can email this domain again.</p>}
                    trigger={<Button size="sm" variant="ghost" disabledReason={blocked} aria-label={`Unblock ${b.domain}`}>Unblock</Button>}
                    onConfirm={async () => {
                      await api.delete(`/platform/domain-blocks/${b.id}`);
                      await refresh();
                    }} />
                </li>
              ))}
            </ul>
          )}
      </Panel>
    </div>
  );
}
