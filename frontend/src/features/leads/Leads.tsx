import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Button, DataTable, PageHeader, toast, useTableState } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { LEAD_STATUSES, type Lead, type LeadStatus } from "../prospecting/types";
import { opts } from "../prospecting/utils";
import { BulkActions } from "./BulkActions";
import { leadColumns } from "./columns";
import { NewLead } from "./NewLead";

const FILTERS = ["status", "email_status", "source", "min_score", "industry", "geography", "tags"] as const;

export default function Leads() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: FILTERS, defaultOrdering: "-score", pageSize: 100 });
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "leads", table.params],
    queryFn: ({ signal }) => api.list<Lead>(wsPath(ws.id, "leads"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const counts = useQuery({
    queryKey: ["ws", ws.id, "leads", "status-counts"],
    queryFn: ({ signal }) => api.get<Record<LeadStatus, number>>(wsPath(ws.id, "leads/status-counts"), undefined, signal),
  });
  const [exporting, setExporting] = useState(false);
  const exportCsv = async () => {
    setExporting(true);
    try {
      await api.download(wsPath(ws.id, "leads/export"), "leads.csv", { ...table.filters, q: table.q });
    } catch (e) {
      toast.error("Export failed", errorMessage(e));
    } finally {
      setExporting(false);
    }
  };
  const add = <NewLead onCreated={(id) => qc.invalidateQueries({ queryKey: ["ws", ws.id] }).then(() => navigate(`${base}/leads/${id}`))} />;
  const status = table.filters.status ?? "";
  const rows = query.data?.data;
  return (
    <>
      <PageHeader title="Leads" description="Score is 70% ICP fit and 30% engagement."
        actions={<>
          <Button asChild permission="leads.import"><Link to={`${base}/import`}><Upload />Import</Link></Button>
          <Button permission="analytics.export" loading={exporting} onClick={() => void exportCsv()}><Download />Export</Button>
          {add}
        </>} />
      <div role="group" aria-label="Filter by status" className="mb-3 flex gap-1 overflow-x-auto">
        {["", ...LEAD_STATUSES].map((s) => (
          <button key={s} type="button" aria-pressed={status === s}
            onClick={() => table.set({ filters: { ...table.filters, status: s } })}
            className={cn("shrink-0 rounded-control border px-3 py-1.5", status === s ? "border-accent bg-accent-soft font-medium" : "border-line bg-surface text-muted hover:text-ink")}>
            {s ? humanize(s) : "All"}
            {s && counts.data && <span className="tabular ml-2">{formatNumber(counts.data[s as LeadStatus])}</span>}
          </button>
        ))}
      </div>
      <DataTable label="Leads" columns={leadColumns(base)} rows={rows} meta={query.data?.meta} state={table}
        getRowId={(r) => r.id} storageKey="leads" onRowClick={(r) => void navigate(`${base}/leads/${r.id}`)}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        searchPlaceholder="Search name, email, company"
        filters={[
          { key: "email_status", label: "Email check", options: opts(["valid", "risky", "invalid", "unknown"], humanize) },
          { key: "source", label: "Source", options: opts(["manual", "import", "enrichment"], humanize) },
          { key: "min_score", label: "Minimum score", options: opts(["25", "50", "75"]) },
        ]}
        bulkActions={(ids, clear) => <BulkActions ids={ids} rows={rows ?? []} clear={clear} />}
        empty={{ title: "No leads yet", description: "Import a file or add a lead by hand to start your pipeline.",
          action: <>{add}<Button asChild><Link to={`${base}/import`}>Import a file</Link></Button></> }} />
    </>
  );
}
