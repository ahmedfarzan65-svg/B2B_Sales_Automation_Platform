import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Badge, ErrorState, FigureStrip, LoadingBlock, PageHeader, Panel, StatFigure } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

interface Data {
  worker: { status: "ok" | "stalled" | "unknown"; last_heartbeat: string | null; oldest_pending_seconds: number };
  queues: Record<string, number>;
  providers: Record<string, { open_alerts: number }>;
  kill_switch: { active: boolean; reason: string };
}

export default function Health() {
  const query = useQuery({ queryKey: ["platform", "health"], queryFn: ({ signal }) => api.get<Data>("/platform/health", undefined, signal), refetchInterval: 15000 });
  const d = query.data;
  return (
    <>
      <PageHeader title="System health" description="Worker, queues and provider alerts. Refreshes every 15 seconds." />
      {query.isPending ? <LoadingBlock rows={6} />
        : !d ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : (
          <div className="flex flex-col gap-5">
            {d.kill_switch.active && <p role="alert" className="rounded-control border border-danger bg-danger-soft px-3 py-2 text-danger">Kill switch is on: {d.kill_switch.reason}. <Link className="underline" to="/platform-admin/kill-switch">Manage</Link></p>}
            <Panel title="Background worker" actions={<Badge tone={d.worker.status === "ok" ? "success" : d.worker.status === "stalled" ? "danger" : "warning"}>{humanize(d.worker.status)}</Badge>}>
              <p>Last heartbeat: {d.worker.last_heartbeat ? formatDateTime(d.worker.last_heartbeat) : "none recorded"}. Oldest waiting event: {d.worker.oldest_pending_seconds} seconds.</p>
            </Panel>
            <FigureStrip>
              {Object.entries(d.queues).map(([k, v]) => <StatFigure key={k} label={humanize(k)} value={v} />)}
            </FigureStrip>
            <Panel title="Open alerts by source" flush>
              {Object.keys(d.providers).length === 0 ? <p className="p-5 text-muted">No open alerts.</p> : (
                <ul>{Object.entries(d.providers).map(([k, v]) => (
                  <li key={k} className="flex justify-between border-b border-line px-5 py-2 last:border-0"><Link className="text-accent hover:underline" to="/platform-admin/alerts">{humanize(k)}</Link><span className="tabular">{v.open_alerts}</span></li>
                ))}</ul>
              )}
            </Panel>
          </div>
        )}
    </>
  );
}
