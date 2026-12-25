import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";

import { workspaceHref } from "@/app/paths";
import { hasRoute } from "@/app/registry";
import { useWorkspace } from "@/auth/workspace";
import {
  Button, controlStyles, EmptyState, ErrorState, FigureStrip, LoadingBlock, PageHeader, Panel, StatFigure, Tabs, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath, type Params } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { CostsTab, ExperimentsTab } from "./Experiments";
import { Bars, columnLabel, DailyChart, FunnelBars, SimpleTable } from "./parts";
import type { Breakdown, Campaigns, FunnelData } from "./types";

const DIMENSIONS = [["mailbox", "Mailbox"], ["template", "Template"], ["campaign", "Campaign"], ["variant", "Variant"], ["icp", "ICP"], ["provider", "Enrichment provider"]] as const;

function useAnalytics<T>(path: string, params: Params = {}) {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "analytics", path, params],
    queryFn: ({ signal }) => api.get<T>(wsPath(ws.id, `analytics/${path}`), params, signal),
    placeholderData: keepPreviousData,
  });
}

function Loaded<T>({ query, children }: { query: ReturnType<typeof useAnalytics<T>>; children: (data: T) => ReactNode }) {
  if (query.isPending) return <LoadingBlock rows={5} />;
  if (query.isError || query.data === undefined) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return <>{children(query.data)}</>;
}

function ExportButton({ report, params, label = "Export CSV" }: { report: string; params?: Params; label?: string }) {
  const ws = useWorkspace();
  const [busy, setBusy] = useState(false);
  return (
    <Button size="sm" permission="analytics.export" loading={busy} onClick={async () => {
      setBusy(true);
      try {
        await api.download(wsPath(ws.id, "analytics/export"), `${report}.csv`, { report, ...params });
      } catch (e) {
        toast.error("Export failed", errorMessage(e));
      } finally {
        setBusy(false);
      }
    }}><Download />{label}</Button>
  );
}

export default function Analytics() {
  const [search, setSearch] = useSearchParams();
  const set = (key: string, value: string) => setSearch((prev) => {
    const next = new URLSearchParams(prev);
    next.set(key, value);
    return next;
  }, { replace: true });
  return (
    <>
      <PageHeader title="Analytics" description="What was sent, what came back, and where leads drop off." />
      <Tabs label="Analytics section" value={search.get("tab") ?? "campaigns"} onValueChange={(v) => set("tab", v)} tabs={[
        { value: "campaigns", label: "Campaigns", content: <CampaignsTab days={Number(search.get("days")) || 30} setDays={(d) => set("days", d)} /> },
        { value: "funnel", label: "Funnel", content: <FunnelTab /> },
        { value: "breakdowns", label: "Breakdowns", content: <BreakdownTab by={search.get("by") ?? "mailbox"} setBy={(b) => set("by", b)} /> },
        { value: "tests", label: "A/B tests", content: <ExperimentsTab /> },
        { value: "costs", label: "Costs", content: <CostsTab /> },
      ]} />
    </>
  );
}

function CampaignsTab({ days, setDays }: { days: number; setDays: (d: string) => void }) {
  const ws = useWorkspace();
  const query = useAnalytics<Campaigns>("campaigns", { days });
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center gap-2">
        <select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)} className={cn(controlStyles, "h-9 w-auto")}>
          {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
        </select>
        <span className="ml-auto flex gap-2">
          <ExportButton report="campaigns" params={{ days }} label="Export by campaign" />
          <ExportButton report="daily" params={{ days }} label="Export by day" />
        </span>
      </div>
      <Loaded query={query}>{(data) => (
        <>
          <FigureStrip>
            <StatFigure label="Sent" value={data.totals.sent ?? 0} />
            {(["delivered", "opened", "replied", "bounced", "unsubscribed"] as const).map((k) => (
              <StatFigure key={k} label={humanize(k)} value={`${data.rates[k] ?? 0}%`} note={`${formatNumber(data.totals[k] ?? 0)} messages`} />
            ))}
          </FigureStrip>
          <p className="text-[13px] text-muted">Rates are a share of sent messages. Open tracking undercounts when images are blocked.</p>
          <Panel title="Daily activity"><DailyChart daily={data.daily} /></Panel>
          <Panel title="By campaign" flush>
            {data.campaigns.length === 0 ? (
              <EmptyState title="No campaigns yet" description="Create one to start measuring replies."
                action={hasRoute("campaigns") && <Button asChild variant="primary"><Link to={workspaceHref(ws.id, "campaigns")}>Go to campaigns</Link></Button>} />
            ) : (
              <SimpleTable label="Campaign results" rows={data.campaigns.map((c) => ({ ...c, status: humanize(c.status) }))} columns={[
                { key: "name", label: "Campaign" }, { key: "status", label: "Status" }, { key: "sent", label: "Sent", numeric: true },
                { key: "replied", label: "Replied", numeric: true }, { key: "reply_rate", label: "Reply %", numeric: true },
                { key: "bounced", label: "Bounced", numeric: true }, { key: "bounce_rate", label: "Bounce %", numeric: true },
              ]} />
            )}
          </Panel>
        </>
      )}</Loaded>
    </div>
  );
}

function FunnelTab() {
  const query = useAnalytics<FunnelData>("funnel");
  return (
    <Panel title="Funnel" description="Leads that reached each step at least once." actions={<ExportButton report="funnel" />}>
      <Loaded query={query}>{(data) => data.stages.every((s) => s.count === 0)
        ? <p className="text-muted">The funnel is empty. Import leads to start it.</p>
        : <FunnelBars data={data} />}</Loaded>
    </Panel>
  );
}

function BreakdownTab({ by, setBy }: { by: string; setBy: (b: string) => void }) {
  const query = useAnalytics<Breakdown>("breakdowns", { by });
  return (
    <Panel title="Breakdown" actions={
      <div className="flex flex-wrap gap-2">
        <select aria-label="Break down by" value={by} onChange={(e) => setBy(e.target.value)} className={cn(controlStyles, "h-8 w-auto")}>
          {DIMENSIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <ExportButton report="breakdowns" params={{ by }} />
      </div>
    }>
      <Loaded query={query}>{(data) => {
        if (data.rows.length === 0) return <p className="text-muted">No data for this view yet. It fills in once emails are sent or leads are enriched.</p>;
        const keys = Object.keys(data.rows[0]!).filter((k) => k !== "key");
        const rated = data.rows.every((r) => typeof r.reply_rate === "number");
        return (
          <div className="flex flex-col gap-5">
            {rated && (
              <figure>
                <figcaption className="mb-2 font-medium">Reply rate</figcaption>
                <Bars label="Reply rate" unit="%" rows={data.rows.map((r) => ({ key: String(r.key), label: String(r.label), value: Number(r.reply_rate) }))} />
              </figure>
            )}
            <SimpleTable label="Breakdown" rows={data.rows} columns={keys.map((k) => ({ key: k, label: columnLabel(k), numeric: typeof data.rows[0]![k] === "number" }))} />
          </div>
        );
      }}</Loaded>
    </Panel>
  );
}
