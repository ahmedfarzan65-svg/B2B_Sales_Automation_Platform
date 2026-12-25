import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, DataTable, Dialog, ErrorState, FigureStrip, FormError, LoadingBlock, Menu, MenuItem, PageHeader,
  StatFigure, Tabs, TextareaField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { PauseResume } from "./PauseResume";
import { STATUS_TONE, type CampaignDetail, type Metrics } from "./types";

export default function CampaignDetailPage() {
  const ws = useWorkspace();
  const { campaignId = "" } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const base = `campaigns/${campaignId}`;
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns"] });
  const campaign = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaignId],
    queryFn: ({ signal }) => api.get<CampaignDetail>(wsPath(ws.id, base), undefined, signal),
  });
  const running = campaign.data?.status === "running" || campaign.data?.status === "scheduled";
  const stats = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaignId, "stats"],
    queryFn: ({ signal }) => api.get<{ metrics: Metrics; enrollments: Record<string, number> }>(wsPath(ws.id, `${base}/stats`), undefined, signal),
    refetchInterval: running ? 30_000 : false,
  });

  if (campaign.isPending) return <LoadingBlock label="Loading campaign" />;
  if (campaign.error) return <ErrorState error={campaign.error} onRetry={() => void campaign.refetch()} />;
  const c = campaign.data;
  const m = stats.data?.metrics;
  const figure = (k: keyof Metrics) => formatNumber(m?.[k]);
  const root = `/app/w/${ws.id}/campaigns`;
  const draft = c.status === "draft";

  return (
    <>
      <PageHeader title={c.name} back={{ to: root, label: "Campaigns" }}
        description={<span className="flex flex-wrap items-center gap-2"><Badge tone={STATUS_TONE[c.status]}>{humanize(c.status)}</Badge>{c.pause_reason || `${c.send_window.start} to ${c.send_window.end}, ${c.timezone}`}</span>}
        actions={
          <>
            <Button asChild><Link to={`${root}/${c.id}/sequence`}>Sequence</Link></Button>
            {["draft", "paused", "scheduled"].includes(c.status) && <Button asChild permission="campaigns.write"><Link to={`${root}/${c.id}/edit`}>Edit</Link></Button>}
            {draft && <Button asChild variant="primary"><Link to={`${root}/${c.id}/review`}>Review and schedule</Link></Button>}
            <PauseResume campaign={c} onDone={refresh} />
            {running && (
              <ConfirmDialog title="Halve the sending speed?" confirmLabel="Slow down"
                consequence={<p>The mailboxes used by this campaign send at half their daily cap. This also slows other campaigns that share them.</p>}
                trigger={<Button permission="deliverability.manage">Throttle</Button>}
                onConfirm={async () => {
                  await api.post(wsPath(ws.id, `${base}/throttle-or-pause`), { action: "throttle" });
                  toast.success("Sending slowed");
                }} />
            )}
            {draft ? (
              <ConfirmDialog danger title={`Delete ${c.name}?`} confirmLabel="Delete draft" consequence={<p>The draft and its sequence are removed.</p>}
                trigger={<Button variant="ghost" permission="campaigns.write">Delete</Button>}
                onConfirm={async () => {
                  await api.delete(wsPath(ws.id, base));
                  toast.success("Draft deleted");
                  qc.removeQueries({ queryKey: ["ws", ws.id, "campaigns", c.id] });
                  await qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns", "list"] });
                  void navigate(root);
                }} />
            ) : c.status !== "archived" && (
              <ConfirmDialog danger title={`Archive ${c.name}?`} confirmLabel="Archive campaign"
                consequence={<p>Unsent messages are cancelled and every active recipient stops. This cannot be undone.</p>}
                trigger={<Button variant="ghost" permission="campaigns.send">Archive</Button>}
                onConfirm={async () => {
                  await api.post(wsPath(ws.id, `${base}/archive`), {});
                  toast.success("Campaign archived");
                  await refresh();
                }} />
            )}
          </>
        } />
      {stats.error ? <ErrorState error={stats.error} onRetry={() => void stats.refetch()} /> : (
        <FigureStrip>
          <StatFigure label="Queued" value={figure("scheduled")} loading={stats.isPending} />
          <StatFigure label="Sent" value={figure("sent")} loading={stats.isPending} />
          <StatFigure label="Replied" value={figure("replied")} loading={stats.isPending} />
          <StatFigure label="Bounced" value={figure("bounced")} loading={stats.isPending} />
          <StatFigure label="Opened" value={figure("opened")} note={c.track_opens ? "Directional only" : "Tracking off"} loading={stats.isPending} />
          <StatFigure label="Unsubscribed" value={figure("unsubscribed")} loading={stats.isPending} />
        </FigureStrip>
      )}
      {stats.data && <StatusBar counts={stats.data.enrollments} />}
      <div className="mt-6">
        <Tabs label="Campaign records" tabs={[
          { value: "recipients", label: "Recipients", content: <Enrollments campaign={c} /> },
          { value: "messages", label: "Messages", content: <Sends campaignId={c.id} onChange={refresh} /> },
        ]} />
      </div>
    </>
  );
}

const SEGMENT: Record<string, string> = {
  active: "bg-accent", waiting: "bg-navy", replied: "bg-success", completed: "bg-line-strong",
  blocked: "bg-warning", stopped: "bg-muted", bounced: "bg-danger", unsubscribed: "bg-danger/60",
};

/** Where every enrolled lead currently stands, as one proportional bar with a text legend. */
function StatusBar({ counts }: { counts: Record<string, number> }) {
  const entries = Object.entries(counts).filter(([, n]) => n > 0);
  const total = entries.reduce((a, [, n]) => a + n, 0);
  if (!total) return null;
  return (
    <section aria-label="Recipient status" className="mt-4 rounded-panel border border-line bg-surface p-4">
      <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" aria-hidden>
        {entries.map(([k, n]) => <span key={k} className={cn("h-3", SEGMENT[k] ?? "bg-muted")} style={{ width: `${(n / total) * 100}%`, minWidth: 4 }} />)}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1">
        {entries.map(([k, n]) => (
          <li key={k} className="flex items-center gap-2"><span className={cn("size-2.5 rounded-full", SEGMENT[k] ?? "bg-muted")} aria-hidden />{humanize(k)} <span className="tabular font-medium">{formatNumber(n)}</span></li>
        ))}
      </ul>
    </section>
  );
}

interface Enrollment {
  id: string; lead: string; status: string; current_node: string; next_step_at: string | null;
  step_count: number; block_reason: string;
}

function Enrollments({ campaign }: { campaign: CampaignDetail }) {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["status"], pageSize: 25 });
  const query = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaign.id, "enrollments", table.params],
    queryFn: ({ signal }) => api.list<Enrollment>(wsPath(ws.id, `campaigns/${campaign.id}/enrollments`), table.params, signal),
    placeholderData: keepPreviousData,
  });
  // The enrolment rows carry only lead ids, so names are fetched per visible row and cached.
  const leads = useQueries({
    queries: (query.data?.data ?? []).map((e) => ({
      queryKey: ["ws", ws.id, "leads", e.lead],
      queryFn: ({ signal }: { signal: AbortSignal }) => api.get<{ contact: { first_name: string; last_name: string; email: string } | null }>(wsPath(ws.id, `leads/${e.lead}`), undefined, signal),
      staleTime: 300_000,
    })),
  });
  const names = new Map(query.data?.data.map((e, i) => [e.lead, leads[i]?.data?.contact]));
  const columns: ColumnDef<Enrollment>[] = [
    { id: "lead", header: "Recipient", enableHiding: false, cell: ({ row }) => {
      const c = names.get(row.original.lead);
      return (
        <Link to={`/app/w/${ws.id}/leads/${row.original.lead}`} className="text-accent hover:underline">
          {c ? `${c.first_name} ${c.last_name}`.trim() || c.email : "View lead"}
        </Link>
      );
    } },
    { id: "status", header: "Status", cell: ({ row }) => <Badge>{humanize(row.original.status)}</Badge> },
    { id: "step", header: "Current step", cell: ({ row }) => row.original.current_node },
    { id: "next", header: "Next action", cell: ({ row }) => formatDateTime(row.original.next_step_at) },
    { id: "reason", header: "Block reason", cell: ({ row }) => (row.original.block_reason ? humanize(row.original.block_reason) : "–") },
  ];
  return (
    <DataTable label="Recipients" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(e) => e.id}
      loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
      filters={[{ key: "status", label: "Status", options: Object.keys(SEGMENT).map((v) => ({ value: v, label: humanize(v) })) }]}
      empty={{ title: "Nobody is enrolled", description: "Recipients appear after you schedule the campaign." }} />
  );
}

interface Job {
  id: string; to_email: string; subject: string; status: string; block_reason: string; variant: string;
  scheduled_at: string | null; sent_at: string | null; mailbox: string;
}

function Sends({ campaignId, onChange }: { campaignId: string; onChange: () => unknown }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: ["status"], pageSize: 25 });
  const [reply, setReply] = useState<Job | null>(null);
  const key = ["ws", ws.id, "sends", campaignId];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Job>(wsPath(ws.id, "sends"), { ...table.params, campaign_id: campaignId }, signal),
    placeholderData: keepPreviousData,
  });
  const done = async () => {
    await Promise.all([qc.invalidateQueries({ queryKey: key }), onChange()]);
  };
  const simulate = useMutation({
    mutationFn: ({ job, kind, body }: { job: Job; kind: string; body?: string }) =>
      api.post(wsPath(ws.id, "dev/simulate"), { send_job_id: job.id, kind, body }),
    onSuccess: async () => {
      toast.success("Event simulated");
      setReply(null);
      await done();
    },
    onError: (e) => toast.error("Not simulated", errorMessage(e)),
  });
  const columns: ColumnDef<Job>[] = [
    { id: "to", header: "To", enableHiding: false, cell: ({ row }) => row.original.to_email },
    { id: "subject", header: "Subject", cell: ({ row }) => row.original.subject },
    { id: "status", header: "Status", cell: ({ row: { original: j } }) => (
      <span className="inline-flex items-center gap-2">
        <Badge tone={j.status === "sent" ? "success" : j.status === "failed" ? "danger" : j.status === "uncertain" ? "warning" : "neutral"}>{humanize(j.status)}</Badge>
        {j.block_reason && <span className="text-[13px] text-muted">{humanize(j.block_reason)}</span>}
      </span>
    ) },
    { id: "variant", header: "Variant", cell: ({ row }) => row.original.variant || "–" },
    { id: "mailbox", header: "Mailbox", cell: ({ row }) => row.original.mailbox },
    { id: "when", header: "Sent or due", cell: ({ row }) => formatDateTime(row.original.sent_at ?? row.original.scheduled_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right", className: "max-w-none" },
      cell: ({ row: { original: j } }) => (
        <span className="inline-flex gap-1">
          {(j.status === "failed" || j.status === "uncertain") && (
            <ConfirmDialog title="Queue this message again?" confirmLabel="It was not delivered, send again"
              consequence={<p>Check the mailbox first. If {j.to_email} already received it, sending again creates a duplicate.</p>}
              trigger={<Button size="sm" permission="campaigns.send">Retry</Button>}
              onConfirm={async () => {
                await api.post(wsPath(ws.id, `sends/${j.id}/retry`), { confirm_not_delivered: true });
                toast.success("Queued again");
                await done();
              }} />
          )}
          {import.meta.env.DEV && j.status === "sent" && (
            <Menu trigger={<Button size="sm" variant="ghost">Simulate (dev)</Button>}>
              <MenuItem onSelect={() => setReply(j)}>Reply…</MenuItem>
              {["hard_bounce", "soft_bounce", "complaint", "open", "click"].map((k) => (
                <MenuItem key={k} onSelect={() => simulate.mutate({ job: j, kind: k })}>{humanize(k)}</MenuItem>
              ))}
            </Menu>
          )}
        </span>
      ) },
  ];
  return (
    <>
      <DataTable label="Messages" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(j) => j.id}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        filters={[{ key: "status", label: "Status", options: ["pending", "sending", "sent", "failed", "uncertain", "cancelled", "blocked"].map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No messages yet", description: "Messages appear once the schedule reaches each recipient." }} />
      {import.meta.env.DEV && <SimulateReply job={reply} onClose={() => setReply(null)} pending={simulate.isPending}
        error={simulate.error ? errorMessage(simulate.error) : undefined}
        onSend={(body) => reply && simulate.mutate({ job: reply, kind: "reply", body })} />}
    </>
  );
}

function SimulateReply({ job, onClose, onSend, pending, error }: {
  job: Job | null; onClose: () => void; onSend: (body: string) => void; pending: boolean; error?: string;
}) {
  const [body, setBody] = useState("Yes, I am interested. Can we talk next week?");
  return (
    <Dialog open={Boolean(job)} onOpenChange={(v) => !v && onClose()} title="Simulate a reply (development only)"
      description={job ? `As if ${job.to_email} had replied.` : undefined}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); onSend(body); }}>
        <TextareaField label="Reply text" value={body} onChange={(e) => setBody(e.target.value)} />
        <FormError message={error} />
        <Button type="submit" variant="primary" loading={pending}>Simulate reply</Button>
      </form>
    </Dialog>
  );
}
