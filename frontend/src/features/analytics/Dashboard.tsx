/** The signed-in person's own arrangement of widgets (FR-ANA-04). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { hasRoute } from "@/app/registry";
import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Button, Checkbox, controlStyles, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, PipelineRibbon, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath, type Params } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, formatMoney, formatNumber, humanize } from "@/lib/format";
import { DailyChart, FunnelBars } from "./parts";
import type { Campaigns, FunnelData, Overview } from "./types";

interface Widget { id: string; size: "small" | "medium" | "large"; hidden: boolean }
interface Layout { widgets: Widget[]; catalogue: { id: string; label: string }[] }

const SPAN = { small: "lg:col-span-4", medium: "lg:col-span-6", large: "lg:col-span-12" };

export default function Dashboard() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const key = ["ws", ws.id, "dashboard"];
  const query = useQuery({ queryKey: key, queryFn: ({ signal }) => api.get<Layout>(wsPath(ws.id, "analytics/dashboard"), undefined, signal) });
  const [draft, setDraft] = useState<Widget[] | null>(null);
  const save = useMutation({
    mutationFn: (widgets: Widget[]) => api.put<{ widgets: Widget[] }>(wsPath(ws.id, "analytics/dashboard"), { widgets }),
    onSuccess: ({ widgets }) => {
      qc.setQueryData<Layout>(key, (old) => old && { ...old, widgets });
      setDraft(null);
      toast.success("Dashboard saved");
    },
    onError: (e) => toast.error("Dashboard not saved", errorMessage(e)),
  });
  const labels = Object.fromEntries((query.data?.catalogue ?? []).map((c) => [c.id, c.label]));
  const widgets = draft ?? query.data?.widgets ?? [];
  const patch = (i: number, p: Partial<Widget>) => setDraft((d) => d!.map((w, j) => (j === i ? { ...w, ...p } : w)));
  const swap = (i: number, by: number) => setDraft((d) => {
    const next = [...d!];
    [next[i], next[i + by]] = [next[i + by]!, next[i]!];
    return next;
  });

  return (
    <>
      <PageHeader title="My dashboard" description="Only you see this arrangement." actions={query.data && (draft ? (
        <>
          <Button onClick={() => setDraft(null)}>Cancel</Button>
          <Button variant="primary" loading={save.isPending} onClick={() => save.mutate(draft)}>Save arrangement</Button>
        </>
      ) : <Button onClick={() => setDraft(query.data.widgets)}>Arrange widgets</Button>)} />
      {query.isPending ? <LoadingBlock rows={6} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : draft ? (
          <Panel flush title="Arrange widgets" className="max-w-2xl">
            <ul>
              {draft.map((w, i) => (
                <li key={w.id} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-2.5 last:border-0">
                  <label className="flex flex-1 basis-44 items-center gap-2">
                    <Checkbox checked={!w.hidden} onCheckedChange={(v) => patch(i, { hidden: v !== true })} />
                    {labels[w.id] ?? humanize(w.id)}
                  </label>
                  <select aria-label={`Width of ${labels[w.id]}`} value={w.size} onChange={(e) => patch(i, { size: e.target.value as Widget["size"] })} className={cn(controlStyles, "h-8 w-auto")}>
                    <option value="small">Narrow</option><option value="medium">Half</option><option value="large">Full width</option>
                  </select>
                  <Button size="icon" variant="ghost" aria-label={`Move ${labels[w.id]} up`} disabled={i === 0} onClick={() => swap(i, -1)}><ArrowUp /></Button>
                  <Button size="icon" variant="ghost" aria-label={`Move ${labels[w.id]} down`} disabled={i === draft.length - 1} onClick={() => swap(i, 1)}><ArrowDown /></Button>
                </li>
              ))}
            </ul>
          </Panel>
        ) : widgets.every((w) => w.hidden) ? (
          <EmptyState title="Every widget is hidden" description="Choose what to show."
            action={<Button variant="primary" onClick={() => setDraft(widgets)}>Arrange widgets</Button>} />
        ) : (
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-12">
            {widgets.filter((w) => !w.hidden).map((w) => (
              <div key={w.id} className={cn("min-w-0", SPAN[w.size])}>
                <Panel title={labels[w.id] ?? humanize(w.id)}><Content id={w.id} /></Panel>
              </div>
            ))}
          </div>
        )}
    </>
  );
}

function Fetch<T>({ path, params, children }: { path: string; params?: Params; children: (data: T) => ReactNode }) {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "widget", path, params],
    queryFn: ({ signal }) => api.get<T>(wsPath(ws.id, path), params, signal),
  });
  if (query.isPending) return <LoadingBlock rows={3} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} className="px-0 py-2" />;
  return <>{children(query.data)}</>;
}

function Go({ to, children }: { to: string; children: ReactNode }) {
  const ws = useWorkspace();
  if (!hasRoute(to)) return null;
  return <p className="mt-3"><Link className="text-accent hover:underline" to={workspaceHref(ws.id, to)}>{children}</Link></p>;
}

function Lines({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="divide-y divide-line">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3 py-1.5"><dt className="min-w-0 break-words">{k}</dt><dd className="tabular shrink-0 font-medium">{v}</dd></div>
      ))}
    </dl>
  );
}

function Content({ id }: { id: string }) {
  const canUsage = useCan("usage.read");
  switch (id) {
    case "ribbon":
      return <Fetch<Overview> path="analytics/overview">{(d) => <PipelineRibbon stages={d.ribbon} />}</Fetch>;
    case "campaign_metrics":
      return <Fetch<Campaigns> path="analytics/campaigns">{(d) => (
        <><Lines rows={[["Sent, last 30 days", formatNumber(d.totals.sent ?? 0)], ["Reply rate", `${d.rates.replied ?? 0}%`], ["Bounce rate", `${d.rates.bounced ?? 0}%`]]} /><Go to="analytics">Open analytics</Go></>
      )}</Fetch>;
    case "daily_activity":
      return <Fetch<Campaigns> path="analytics/campaigns">{(d) => <DailyChart daily={d.daily} compact />}</Fetch>;
    case "funnel":
      return <Fetch<FunnelData> path="analytics/funnel">{(d) => <FunnelBars data={d} />}</Fetch>;
    case "pipeline":
      return <Fetch<{ open_count: number; open_value: number; weighted_value: number; won_value: number }> path="forecast">{(d) => (
        <><Lines rows={[["Open deals", formatNumber(d.open_count)], ["Open value", formatMoney(d.open_value)], ["Weighted forecast", formatMoney(d.weighted_value)], ["Won", formatMoney(d.won_value)]]} /><Go to="pipeline">Open pipeline</Go></>
      )}</Fetch>;
    case "tasks":
      return <Fetch<{ id: string; title: string; due_at: string | null }[]> path="tasks" params={{ assignee: "me", status: "open", page_size: 5 }}>{(rows) => (
        <>{rows.length === 0 ? <p className="text-muted">Nothing assigned to you.</p> : <Lines rows={rows.map((t) => [t.title, formatDate(t.due_at)])} />}<Go to="tasks">Open tasks</Go></>
      )}</Fetch>;
    case "usage":
      return canUsage ? <Fetch<{ meters: { meter: string; used: number; limit: number }[] }> path="plans/usage">{(d) => (
        <><Lines rows={d.meters.map((m) => [humanize(m.meter), `${formatNumber(m.used)} of ${formatNumber(m.limit)}`])} /><Go to="settings/billing">Plan and billing</Go></>
      )}</Fetch> : <p className="text-muted">Your role cannot see plan usage.</p>;
    case "deliverability":
      return <Fetch<{ mailboxes: { id: string; email: string; status: string; health_score: number }[] }> path="deliverability">{(d) => (
        d.mailboxes.length === 0 ? <><p className="text-muted">No mailbox is connected.</p><Go to="settings/mailboxes">Connect a mailbox</Go></>
          : <><Lines rows={d.mailboxes.slice(0, 5).map((m) => [m.email, `${humanize(m.status)}, health ${formatNumber(m.health_score)}`])} /><Go to="deliverability">Open deliverability</Go></>
      )}</Fetch>;
    case "inbox":
      return <Fetch<Overview> path="analytics/overview">{(d) => (
        <><Lines rows={[["Unread replies", formatNumber(d.unread_replies)], ["Replies to review", formatNumber(d.replies_to_review)]]} /><Go to="review">Review replies</Go></>
      )}</Fetch>;
    default:
      return <p className="text-muted">This widget is not available.</p>;
  }
}
