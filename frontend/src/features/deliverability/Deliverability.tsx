import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, chartAxis, chartColors, chartGrid, chartTooltip, ConfirmDialog, Dialog, EmptyState, ErrorState, FigureStrip, FormError,
  LoadingBlock, PageHeader, Panel, SelectField, StatFigure, TextareaField, TextField, toast,
} from "@/components/ui";
import { motionAllowed } from "@/lib/motion";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDate, formatNumber, humanize } from "@/lib/format";
import { Blocklist, type BlocklistState } from "./Blocklist";
import { HealthGauge, RateBar } from "./HealthGauge";
import { RampPanel } from "./Ramp";

interface Policy { max_complaint_rate: string; max_bounce_rate: string; min_health_score: string; min_sample: number }
interface BoxSummary {
  id: string; email: string; provider: string; status: string; pause_reason: string; health_score: number;
  daily_limit: number; todays_cap: number; throttle_factor: number;
}
interface Overview {
  mailboxes: BoxSummary[];
  policy: Policy;
  totals: { sent: number; delivered: number; replied: number; bounced: number; complaints: number; unsubscribed: number };
  series: { date: string; sent: number; replied: number; bounced: number }[];
  domains: { id: string; domain: string; spf: string; dkim: string; dmarc: string; blocklist?: BlocklistState; blocklist_checked_at?: string | null }[];
}
interface Health {
  bounce_rate: number; complaint_rate: number; reply_rate: number; sent: number; window_days: number; warmup_cap: number;
  advice: string[]; history: { at: string; score: number }[];
}

export default function Deliverability() {
  const ws = useWorkspace();
  const key = ["ws", ws.id, "deliverability"];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<Overview>(wsPath(ws.id, "deliverability"), undefined, signal),
    refetchInterval: 60_000,
  });
  if (query.isPending) return <LoadingBlock label="Loading deliverability" />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const d = query.data;
  const minimum = Number(d.policy.min_health_score);
  const live = d.mailboxes.filter((m) => m.status !== "disconnected");
  const alerts = [
    ...live.filter((m) => m.status !== "active").map((m) => `${m.email} is ${m.status}. ${m.pause_reason}`),
    ...live.filter((m) => m.status === "active" && m.throttle_factor < 1).map((m) => `${m.email} is throttled to ${Math.round(m.throttle_factor * 100)}% because bounces are rising.`),
    ...d.domains.filter((x) => [x.spf, x.dkim, x.dmarc].includes("fail")).map((x) => `${x.domain} fails ${(["spf", "dkim", "dmarc"] as const).filter((k) => x[k] === "fail").map((k) => k.toUpperCase()).join(", ")}.`),
    ...d.domains.filter((x) => x.blocklist?.status === "listed").map((x) => `${x.domain} is on a blocklist.`),
  ];
  const anySent = d.series.some((s) => s.sent || s.bounced || s.replied);

  return (
    <>
      <PageHeader title="Deliverability" description="Mailbox and domain health. Mailboxes pause themselves when a limit is breached."
        actions={<><PlacementDialog mailboxes={live.filter((m) => m.status === "active")} /><PolicyDialog policy={d.policy} /></>} />
      {alerts.length > 0 && (
        <section role="alert" aria-label="Alerts" className="mb-4 rounded-panel border border-warning/40 bg-warning-soft px-4 py-3">
          <h2 className="text-[17px]">Needs attention</h2>
          <ul className="mt-1 list-disc pl-5">{alerts.map((a) => <li key={a}>{a}</li>)}</ul>
          <Link to={`/app/w/${ws.id}/settings/domains`} className="mt-1 inline-block text-accent underline">Check domain records</Link>
        </section>
      )}
      <FigureStrip>
        <StatFigure label="Sent" value={formatNumber(d.totals.sent)} />
        <StatFigure label="Delivered" value={formatNumber(d.totals.delivered)} />
        <StatFigure label="Replied" value={formatNumber(d.totals.replied)} />
        <StatFigure label="Bounced" value={formatNumber(d.totals.bounced)} />
        <StatFigure label="Complaints" value={formatNumber(d.totals.complaints)} />
        <StatFigure label="Unsubscribed" value={formatNumber(d.totals.unsubscribed)} />
      </FigureStrip>

      <div className="mt-6 flex flex-col gap-6">
        <Panel title="Mailbox health" flush>
          {live.length === 0 ? (
            <EmptyState title="No mailboxes to monitor" description="Connect a mailbox to start measuring health."
              action={<Button asChild variant="primary"><Link to={`/app/w/${ws.id}/settings/mailboxes`}>Connect mailbox</Link></Button>} />
          ) : (
            <ul className="divide-y divide-line">{live.map((m) => <MailboxHealth key={m.id} box={m} policy={d.policy} minimum={minimum} />)}</ul>
          )}
        </Panel>
        <Panel title="Last 30 days" description="Messages per day, with replies and bounces.">
          {!anySent ? <p className="text-muted">Nothing has been sent in the last 30 days.</p> : (
            <>
              <div className="h-64" aria-hidden>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.series} margin={{ left: -20 }}>
                    <CartesianGrid {...chartGrid} />
                    <XAxis dataKey="date" {...chartAxis} tickFormatter={(v: string) => v.slice(5)} minTickGap={24} />
                    <YAxis {...chartAxis} allowDecimals={false} />
                    <Tooltip {...chartTooltip} />
                    <Legend />
                    <Bar dataKey="sent" name="Sent" fill={chartColors[0]} isAnimationActive={motionAllowed()} animationDuration={700} />
                    <Bar dataKey="replied" name="Replied" fill={chartColors[3]} isAnimationActive={motionAllowed()} animationDuration={700} />
                    <Bar dataKey="bounced" name="Bounced" fill={chartColors[4]} isAnimationActive={motionAllowed()} animationDuration={700} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <details className="mt-3">
                <summary className="text-accent">Show as a table</summary>
                <div className="mt-2 max-h-64 overflow-auto">
                  <table className="w-full text-left">
                    <thead><tr className="border-b border-line text-muted"><th scope="col">Date</th><th scope="col">Sent</th><th scope="col">Replied</th><th scope="col">Bounced</th></tr></thead>
                    <tbody>{d.series.filter((s) => s.sent || s.replied || s.bounced).map((s) => (
                      <tr key={s.date} className="border-b border-line"><th scope="row" className="font-normal">{formatDate(s.date)}</th><td>{s.sent}</td><td>{s.replied}</td><td>{s.bounced}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </details>
            </>
          )}
        </Panel>
        <RampPanel mailboxes={live} />
        <Panel title="Domains" flush>
          {d.domains.length === 0 ? (
            <EmptyState title="No domains checked" action={<Button asChild><Link to={`/app/w/${ws.id}/settings/domains`}>Add a domain</Link></Button>} />
          ) : (
            <ul className="divide-y divide-line">
              {d.domains.map((x) => (
                <li key={x.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <span className="min-w-0 flex-1 break-all font-medium">{x.domain}</span>
                  {(["spf", "dkim", "dmarc"] as const).map((k) => (
                    <Badge key={k} tone={x[k] === "pass" ? "success" : x[k] === "fail" ? "danger" : "neutral"}>{k.toUpperCase()} {x[k]}</Badge>
                  ))}
                  <Blocklist id={x.id} domain={x.domain} state={x.blocklist} checkedAt={x.blocklist_checked_at} />
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </>
  );
}

function MailboxHealth({ box, policy, minimum }: { box: BoxSummary; policy: Policy; minimum: number }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const health = useQuery({
    queryKey: ["ws", ws.id, "deliverability", "mailbox", box.id, box.status],
    queryFn: ({ signal }) => api.get<Health>(wsPath(ws.id, `mailboxes/${box.id}/health`), undefined, signal),
  });
  const action = useMutation({
    mutationFn: (verb: "pause" | "resume") => api.post(wsPath(ws.id, `mailboxes/${box.id}/${verb}`), {}),
    onSuccess: (_, v) => toast.success(v === "pause" ? "Mailbox paused" : "Mailbox resumed"),
    onError: (e) => toast.error("Action failed", errorMessage(e)),
    onSettled: () => Promise.all([qc.invalidateQueries({ queryKey: ["ws", ws.id, "deliverability"] }), qc.invalidateQueries({ queryKey: ["ws", ws.id, "mailboxes"] })]),
  });
  const h = health.data;
  return (
    <li className="grid gap-4 px-5 py-5 md:grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)]">
      <HealthGauge score={box.health_score} minimum={minimum} />
      <div className="min-w-0">
        <p className="break-all font-medium">{box.email}</p>
        <p className="mt-1 flex flex-wrap items-center gap-2">
          <Badge tone={box.status === "active" ? "success" : "warning"}>{humanize(box.status)}</Badge>
          <span className="tabular text-[13px] text-muted">{box.todays_cap} of {box.daily_limit} a day now</span>
        </p>
        {h?.advice.map((a) => <p key={a} className="mt-1 text-[13px] text-warning">{a}</p>)}
        <div className="mt-3 flex gap-2">
          {box.status === "active" ? (
            <Button size="sm" permission="mailboxes.manage" loading={action.isPending} onClick={() => action.mutate("pause")}>Pause</Button>
          ) : (
            <ConfirmDialog title={`Resume ${box.email}?`} confirmLabel="Resume mailbox"
              consequence={<p>Its health score resets to 100. Resume only after fixing what caused the pause.</p>}
              trigger={<Button size="sm" permission="mailboxes.manage">Resume</Button>}
              onConfirm={async () => { await action.mutateAsync("resume"); }} />
          )}
        </div>
      </div>
      <div className="flex min-w-0 flex-col gap-3">
        {health.isPending ? <LoadingBlock rows={3} /> : health.error ? <ErrorState className="p-0" error={health.error} onRetry={() => void health.refetch()} /> : (
          <>
            <RateBar label={`Bounce rate, ${h!.window_days} days`} rate={h!.bounce_rate} limit={Number(policy.max_bounce_rate)} />
            <RateBar label="Complaint rate" rate={h!.complaint_rate} limit={Number(policy.max_complaint_rate)} />
            {h!.history.length > 1 ? (
              <figure>
                <div className="h-16" aria-hidden>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={h!.history}>
                      <YAxis domain={[0, 100]} hide />
                      <Tooltip {...chartTooltip} labelFormatter={() => ""} />
                      <Line dataKey="score" name="Score" stroke={chartColors[0]} strokeWidth={2} dot={false} isAnimationActive={motionAllowed()} animationDuration={700} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <figcaption className="text-xs text-muted">Score trend: {Math.round(h!.history[0]!.score)} to {Math.round(h!.history.at(-1)!.score)}</figcaption>
              </figure>
            ) : <p className="text-xs text-muted">{formatNumber(h!.sent)} sent in this window. The score trend appears after more snapshots.</p>}
          </>
        )}
      </div>
    </li>
  );
}

function PolicyDialog({ policy }: { policy: Policy }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const initial = () => ({
    complaint: String(+(Number(policy.max_complaint_rate) * 100).toFixed(3)), bounce: String(+(Number(policy.max_bounce_rate) * 100).toFixed(2)),
    score: String(Number(policy.min_health_score)), sample: String(policy.min_sample),
  });
  const [v, setV] = useState(initial);
  const save = useMutation({
    mutationFn: () => api.patch(wsPath(ws.id, "deliverability/policy"), {
      max_complaint_rate: (Number(v.complaint) / 100).toFixed(5), max_bounce_rate: (Number(v.bounce) / 100).toFixed(5),
      min_health_score: v.score, min_sample: Number(v.sample),
    }),
    onSuccess: async () => {
      toast.success("Limits saved");
      setOpen(false);
      await qc.invalidateQueries({ queryKey: ["ws", ws.id, "deliverability"] });
    },
  });
  const complaintBad = !(Number(v.complaint) > 0 && Number(v.complaint) < 0.3);
  const field = (k: keyof typeof v) => ({ value: v[k], onChange: (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value }) });
  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) { setV(initial()); save.reset(); } }} title="Automatic pause limits"
      trigger={<Button permission="deliverability.manage">Limits</Button>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!complaintBad) save.mutate(); }}>
        <TextField label="Maximum complaint rate (%)" type="number" step="0.01" error={complaintBad ? "Must be above 0 and below 0.30%." : undefined} {...field("complaint")} />
        <TextField label="Maximum bounce rate (%)" type="number" step="0.1" min={0.1} max={50} {...field("bounce")} />
        <TextField label="Minimum health score" type="number" min={0} max={100} {...field("score")} />
        <TextField label="Minimum messages before rates count" type="number" min={1} {...field("sample")} />
        <FormError message={save.error ? errorMessage(save.error) : undefined} />
        <Button type="submit" variant="primary" loading={save.isPending}>Save limits</Button>
      </form>
    </Dialog>
  );
}

function PlacementDialog({ mailboxes }: { mailboxes: BoxSummary[] }) {
  const ws = useWorkspace();
  const [mailbox, setMailbox] = useState("");
  const [seeds, setSeeds] = useState("");
  const [subject, setSubject] = useState("Placement check");
  const [body, setBody] = useState("This is a placement test for our sending setup. No reply is needed.");
  const run = useMutation({
    mutationFn: () => api.post<{ results: { email: string; status: string; reason: string }[] }>(wsPath(ws.id, "deliverability/placement-test"), {
      mailbox_id: mailbox || mailboxes[0]?.id, seeds: seeds.split(/[\s,;]+/).filter(Boolean), subject, body,
    }),
  });
  return (
    <Dialog title="Seed placement test" description="Send to up to 5 inboxes your team owns, then look where the message landed."
      trigger={<Button permission="deliverability.manage" disabledReason={!mailboxes.length ? "Connect an active mailbox first." : undefined}>Placement test</Button>}>
      <form className="flex flex-col gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); run.mutate(); }}>
        <SelectField label="From" value={mailbox || mailboxes[0]?.id} onChange={(e) => setMailbox(e.target.value)} options={mailboxes.map((m) => ({ value: m.id, label: m.email }))} />
        <TextField label="Seed addresses" hint="Team members or connected mailboxes, separated by commas." value={seeds} onChange={(e) => setSeeds(e.target.value)} />
        <TextField label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} />
        <TextareaField label="Message" value={body} onChange={(e) => setBody(e.target.value)} />
        <FormError message={run.error ? errorMessage(run.error) : undefined} />
        {run.data && <ul role="status">{run.data.results.map((r) => <li key={r.email} className="break-all">{r.email}: {humanize(r.status)} {r.reason && humanize(r.reason)}</li>)}</ul>}
        <Button type="submit" variant="primary" loading={run.isPending} disabled={!seeds.trim()}>Send test</Button>
      </form>
    </Dialog>
  );
}
