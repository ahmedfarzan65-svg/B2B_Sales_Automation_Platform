import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Copy, Download, Plus, Upload } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { NameCell } from "@/components/ui/NameCell";
import { useWorkspace } from "@/auth/workspace";
import { Button, controlStyles, DataTable, PageHeader, toast, useTableState, type TableFilter } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import { Score } from "../prospecting/bits";
import type { Company } from "../prospecting/types";
import { opts, useIcpOptions } from "../prospecting/utils";
import { CompanyForm } from "./CompanyForm";

const FILTERS = ["industry", "geography", "revenue_band", "employee_min", "employee_max", "icp"] as const;
type Row = Company & { fit?: number; why?: string };
interface Facets { industries: string[]; geographys?: string[]; geographies?: string[]; revenue_bands: string[]; total: number }

export default function Companies() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: FILTERS, defaultOrdering: "name" });
  const icps = useIcpOptions().data?.data.filter((i) => i.current_version > 0) ?? [];
  const icpId = table.filters.icp;
  const base = `/app/w/${ws.id}`;

  const facets = useQuery({
    queryKey: ["ws", ws.id, "companies", "facets"],
    queryFn: ({ signal }) => api.get<Facets>(wsPath(ws.id, "companies/facets"), undefined, signal),
  });
  const list = useQuery({
    queryKey: ["ws", ws.id, "companies", table.params],
    enabled: !icpId,
    queryFn: ({ signal }) => api.list<Row>(wsPath(ws.id, "companies"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  // With an ICP chosen the server ranks the filtered companies by fit (top 200).
  const ranked = useQuery({
    queryKey: ["ws", ws.id, "companies", "fit", table.q, table.filters],
    enabled: Boolean(icpId),
    queryFn: async () => {
      const { icp, ...rest } = table.filters;
      const rows = await api.post<{ company: Company; score: number; contributions: { points: number; detail: string }[] }[]>(
        wsPath(ws.id, "lookalikes"),
        { icp_id: icp, method: "rules", limit: 200, filters: { ...rest, ...(table.q ? { q: table.q } : {}) } });
      return rows.map((r): Row => ({
        ...r.company, fit: r.score,
        why: r.contributions.filter((c) => c.points !== 0).map((c) => c.detail).join("; "),
      }));
    },
  });
  const active = icpId ? ranked : list;
  const rows = icpId ? ranked.data : list.data?.data;

  const columns: ColumnDef<Row>[] = [
    { id: "name", header: "Company", enableHiding: false, meta: { sortKey: icpId ? undefined : "name" }, cell: ({ row }) =>
      <NameCell name={row.original.name} square><Link to={`${base}/companies/${row.original.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-accent hover:underline">{row.original.name}</Link></NameCell> },
    ...(icpId ? [{ id: "fit", header: "Fit", cell: ({ row }: { row: { original: Row } }) =>
      <span title={row.original.why}><Score value={row.original.fit ?? 0} label="Fit" /></span> }] : []),
    { id: "domain", header: "Domain", cell: ({ row }) => row.original.domain ?? "–" },
    { id: "industry", header: "Industry", cell: ({ row }) => row.original.industry || "–" },
    { id: "geography", header: "Location", cell: ({ row }) => row.original.geography || "–" },
    { id: "employees", header: "Employees", meta: { align: "right", sortKey: icpId ? undefined : "employee_count" },
      cell: ({ row }) => formatNumber(row.original.employee_count) },
    ...(icpId ? [] : [{ id: "contacts", header: "Contacts", meta: { align: "right" as const },
      cell: ({ row }: { row: { original: Row } }) => formatNumber(row.original.contact_count) }]),
  ];
  const f = facets.data;
  const filters: TableFilter[] = [
    { key: "industry", label: "Industry", options: opts(f?.industries ?? []) },
    { key: "geography", label: "Location", options: opts(f?.geographies ?? f?.geographys ?? []) },
    { key: "revenue_band", label: "Revenue", options: opts(f?.revenue_bands ?? []) },
    { key: "icp", label: "Fit to ICP", options: icps.map((i) => ({ value: i.id, label: i.name })) },
  ];
  const [exporting, setExporting] = useState(false);
  const exportCsv = async () => {
    setExporting(true);
    try {
      const rest = Object.fromEntries(Object.entries(table.filters).filter(([k]) => k !== "icp"));
      await api.download(wsPath(ws.id, "companies/export"), "companies.csv", { ...rest, q: table.q });
    } catch (e) {
      toast.error("Export failed", errorMessage(e));
    } finally {
      setExporting(false);
    }
  };
  const add = <CompanyForm trigger={<Button variant="primary" permission="leads.write"><Plus />Add company</Button>}
    onSaved={(c) => qc.invalidateQueries({ queryKey: ["ws", ws.id] }).then(() => navigate(`${base}/companies/${c.id}`))} />;
  const bound = (key: "employee_min" | "employee_max", label: string) => (
    <input aria-label={label} placeholder={label} inputMode="numeric" defaultValue={table.filters[key] ?? ""}
      key={`${key}:${table.filters[key] ?? ""}`} className={cn(controlStyles, "h-9 w-28")}
      onBlur={(e) => {
        const v = e.target.value.replace(/\D/g, "");
        if (v !== (table.filters[key] ?? "")) table.set({ filters: { ...table.filters, [key]: v } });
      }}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />
  );
  return (
    <>
      <PageHeader title="Companies" description={f ? `${formatNumber(f.total)} in this workspace` : "Accounts you research and sell to."}
        actions={<>
          <Button asChild><Link to={`${base}/companies/duplicates`}><Copy />Find duplicates</Link></Button>
          <Button asChild permission="leads.import"><Link to={`${base}/import`}><Upload />Import</Link></Button>
          <Button permission="analytics.export" loading={exporting} onClick={() => void exportCsv()}><Download />Export</Button>
          {add}
        </>} />
      {icpId && <p className="mb-3 text-[13px] text-muted">Ranked by rules fit against the chosen ICP. The best 200 matches for your filters are shown.</p>}
      <DataTable label="Companies" columns={columns} rows={rows} meta={icpId ? undefined : list.data?.meta} state={table}
        getRowId={(r) => r.id} storageKey="companies" onRowClick={(r) => void navigate(`${base}/companies/${r.id}`)}
        loading={active.isPending} fetching={active.isFetching} error={active.error} onRetry={() => void active.refetch()}
        searchPlaceholder="Search name, domain, industry" filters={filters}
        toolbar={<>{bound("employee_min", "Min staff")}{bound("employee_max", "Max staff")}</>}
        empty={{ title: "No companies yet", description: "Add one by hand or import a CSV or spreadsheet.", action: add }} />
    </>
  );
}
