import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, StatFigure, FigureStrip, TextField, toast,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { linearSteps, outline } from "./graph";
import { TestSendDialog } from "./TestSendDialog";
import type { CampaignDetail, DryRun, MailboxOption } from "./types";

export default function ReviewPage() {
  const ws = useWorkspace();
  const { campaignId = "" } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [startAt, setStartAt] = useState("");
  const [sample, setSample] = useState<string>();
  const campaign = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaignId],
    queryFn: ({ signal }) => api.get<CampaignDetail>(wsPath(ws.id, `campaigns/${campaignId}`), undefined, signal),
  });
  const mailboxes = useQuery({
    queryKey: ["ws", ws.id, "mailboxes", "options"],
    queryFn: ({ signal }) => api.list<MailboxOption>(wsPath(ws.id, "mailboxes"), { page_size: 200 }, signal),
  });
  const dry = useMutation({ mutationFn: () => api.post<DryRun>(wsPath(ws.id, `campaigns/${campaignId}/dry-run`)) });

  if (campaign.isPending) return <LoadingBlock label="Loading campaign" />;
  if (campaign.error) return <ErrorState error={campaign.error} onRetry={() => void campaign.refetch()} />;
  const c = campaign.data;
  const back = { to: `/app/w/${ws.id}/campaigns/${c.id}`, label: "Campaign" };
  if (c.status !== "draft") {
    return (
      <>
        <PageHeader title="Review and schedule" back={back} />
        <EmptyState title="This campaign is already launched" description={`Status: ${humanize(c.status)}.`}
          action={<Button asChild variant="primary"><Link to={back.to}>Open campaign</Link></Button>} />
      </>
    );
  }
  const chosen = (mailboxes.data?.data ?? []).filter((m) => c.mailbox_ids.includes(m.id) && m.status === "active");
  const firstEmail = (linearSteps(c.graph) ?? outline(c.graph).map((r) => r.node)).find((n) => n.type === "email");
  const emailData = firstEmail?.data ?? {};
  const report = dry.data;
  const picked = report?.samples.find((s) => s.lead_id === sample) ?? report?.samples.find((s) => s.subject !== undefined);
  const scheduleBlock = !report ? "Run the dry run first." : !report.valid ? "Fix the problems first." : !report.eligible_count ? "Nobody is eligible." : undefined;

  return (
    <>
      <PageHeader title={`Review: ${c.name}`} back={back} description="Check who receives what before anything is scheduled."
        actions={
          <>
            <Button asChild><Link to={`/app/w/${ws.id}/campaigns/${c.id}/edit`}>Edit settings</Link></Button>
            <Button asChild><Link to={`/app/w/${ws.id}/campaigns/${c.id}/sequence`}>Edit sequence</Link></Button>
            <TestSendDialog mailboxes={chosen} subject={String(emailData.subject ?? "")} body={String(emailData.body ?? "")} />
          </>
        } />
      <div className="flex flex-col gap-6">
        <Panel title="Dry run" description="Simulates scheduling. Nothing is written or sent."
          actions={<Button variant={report ? "secondary" : "primary"} permission="campaigns.write" loading={dry.isPending} onClick={() => dry.mutate()}>{report ? "Run again" : "Run dry run"}</Button>}>
          {dry.error ? <ErrorState className="p-0" error={dry.error} onRetry={() => dry.mutate()} />
            : dry.isPending ? <LoadingBlock label="Checking recipients" />
              : !report ? <p className="text-muted">Run the dry run to see eligibility, blocked recipients and the estimated sending days.</p> : (
                <div className="flex flex-col gap-5">
                  <ul className="flex flex-col gap-1.5" aria-label="Checklist">
                    {report.errors.map((e) => <li key={e} className="flex gap-2 text-danger"><CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{e}</li>)}
                    {report.warnings.map((e) => <li key={e} className="flex gap-2 text-warning"><TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{e}</li>)}
                    {report.valid && <li className="flex gap-2 text-success"><CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden />Settings and sequence are valid.</li>}
                  </ul>
                  <FigureStrip>
                    <StatFigure label="Eligible" value={formatNumber(report.eligible_count)} />
                    <StatFigure label="Blocked" value={formatNumber(report.blocked_count)} />
                    <StatFigure label="Sending days" value={formatNumber(report.sending_days)} />
                    <StatFigure label="First send" value={report.first_send_at ? formatDateTime(report.first_send_at) : "–"} />
                  </FigureStrip>
                  {report.blocked_count > 0 && (
                    <div>
                      <h3 className="mb-2 text-[15px]">Why people are blocked</h3>
                      <ul className="flex flex-col gap-1.5">
                        {Object.entries(report.blocked_reasons).map(([reason, n]) => (
                          <li key={reason} className="grid grid-cols-[minmax(0,14rem)_minmax(0,1fr)_auto] items-center gap-3">
                            <span className="truncate">{humanize(reason)}</span>
                            <span className="h-2 rounded-full bg-line" aria-hidden><span className="block h-2 rounded-full bg-warning" style={{ width: `${(n / report.blocked_count) * 100}%` }} /></span>
                            <span className="tabular font-medium">{formatNumber(n)}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {report.samples.length > 0 && (
                    <div className="grid gap-4 lg:grid-cols-2">
                      <div className="min-w-0">
                        <h3 className="mb-2 text-[15px]">First {report.samples.length} recipients</h3>
                        <ul className="max-h-80 overflow-y-auto rounded-control border border-line">
                          {report.samples.map((s) => (
                            <li key={s.lead_id} className="border-b border-line last:border-0">
                              <button type="button" aria-current={picked?.lead_id === s.lead_id || undefined} onClick={() => setSample(s.lead_id)}
                                className={cn("flex w-full items-center justify-between gap-2 px-3 py-2 text-left hover:bg-paper", picked?.lead_id === s.lead_id && "bg-accent-soft")}>
                                <span className="min-w-0 truncate">{s.email ?? "No email address"}</span>
                                <Badge tone={s.eligible ? "success" : "warning"}>{s.eligible ? "Eligible" : humanize(s.reason ?? "blocked")}</Badge>
                              </button>
                            </li>
                          ))}
                        </ul>
                      </div>
                      <article aria-label="Rendered preview" className="min-w-0 rounded-control border border-line bg-paper p-4">
                        {picked?.subject !== undefined ? (
                          <>
                            <p className="border-b border-line pb-2 font-medium">{picked.subject || "(no subject)"}</p>
                            <p className="mt-3 whitespace-pre-wrap break-words">{picked.body}</p>
                          </>
                        ) : <p className="text-muted">No preview for this recipient.</p>}
                      </article>
                    </div>
                  )}
                </div>
              )}
        </Panel>
        <Panel title="Schedule">
          <div className="flex flex-col items-start gap-4">
            <TextField label="Start time (optional)" type="datetime-local" value={startAt} onChange={(e) => setStartAt(e.target.value)}
              hint={`Your local time. Messages only go out inside ${c.send_window.start} to ${c.send_window.end}, ${c.timezone}.`} />
            <ConfirmDialog title={`Schedule ${c.name}?`} confirmLabel="Schedule campaign"
              consequence={<p>Messages start going out to real recipients. You can pause at any time, but sent messages cannot be recalled.</p>}
              facts={[
                ["Recipients", formatNumber(report?.eligible_count)],
                ["Blocked and skipped", formatNumber(report?.blocked_count)],
                ["Mailboxes", chosen.map((m) => m.email).join(", ") || "None"],
                ["Starts", startAt ? formatDateTime(new Date(startAt).toISOString()) : "Now"],
                ["Sending days", formatNumber(report?.sending_days)],
              ]}
              trigger={<Button variant="primary" permission="campaigns.send" disabledReason={scheduleBlock}>Schedule campaign</Button>}
              onConfirm={async () => {
                const r = await api.post<{ eligible_count: number }>(wsPath(ws.id, `campaigns/${c.id}/schedule`),
                  startAt ? { start_at: new Date(startAt).toISOString() } : {});
                toast.success("Campaign scheduled", `${r.eligible_count} recipients enrolled.`);
                await qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns"] });
                void navigate(back.to);
              }} />
          </div>
        </Panel>
      </div>
    </>
  );
}
