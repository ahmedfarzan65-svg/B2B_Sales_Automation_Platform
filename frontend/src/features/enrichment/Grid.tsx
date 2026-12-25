import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Play, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { NameCell } from "@/components/ui/NameCell";
import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Button, ConfirmDialog, controlStyles, DataTable, Menu, MenuItem, PageHeader, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import { LeadStatusBadge, EmailWithStatus } from "../prospecting/bits";
import { leadName, type Lead } from "../prospecting/types";
import { useLists } from "../prospecting/utils";
import { ColumnDialog } from "./ColumnDialog";
import type { Column } from "./model";
import { RunDialog, type Scope } from "./RunDialog";

type Row = Lead & { columns: Record<string, { value?: unknown; error?: string } | null> };

export default function Grid() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const canRun = useCan("enrichment.run");
  const table = useTableState({ filterKeys: ["list", "status", "email_status"], pageSize: 50 });
  const [, setSearch] = useSearchParams();
  const lists = useLists().data?.data ?? [];
  const [scope, setScope] = useState<Scope>();
  const [pending, setPending] = useState<{ column: Column; ids: string[]; clear: () => void }>();

  const { list, ...filters } = table.params;
  const params = { ...filters, ...(list ? { lead_list_id: list } : {}) };
  const rows = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "grid", params],
    queryFn: ({ signal }) => api.list<Row>(wsPath(ws.id, "enrichment/grid"), params, signal),
    placeholderData: keepPreviousData,
  });
  const defs = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "columns"],
    queryFn: ({ signal }) => api.get<{ columns: Column[]; fields: string[] }>(wsPath(ws.id, "enrichment/columns"), undefined, signal),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "enrichment"] });

  const runColumn = async (column: Column, ids: string[]) => {
    const r = await api.post<{ status: string; processed: number; errors: number; total?: number }>(
      wsPath(ws.id, `enrichment/columns/${column.id}/run`), { lead_ids: ids });
    if (r.status === "queued") toast.info("Column queued", `${formatNumber(r.total)} leads will be filled in the background.`);
    else if (r.errors) toast.error(`${column.name}: ${r.errors} rows failed`, "Hover a failed cell to see why.");
    else toast.success(`${column.name} filled`, `${formatNumber(r.processed)} leads`);
    await refresh();
  };

  const custom: ColumnDef<Row>[] = (defs.data?.columns ?? []).map((c) => ({
    id: c.id,
    header: () => (
      <span className="inline-flex items-center gap-1">
        {c.name}
        <Menu trigger={<Button size="sm" variant="ghost" aria-label={`Options for column ${c.name}`}>…</Button>}>
          <MenuItem disabled={!canRun} onSelect={() => setPending({ column: c, ids: rows.data?.data.map((r) => r.id) ?? [], clear: () => {} })}>
            <Play className="size-4" />Run on this page
          </MenuItem>
          <MenuItem disabled={!canRun} onSelect={() => void (async () => {
            try {
              await api.delete(wsPath(ws.id, `enrichment/columns/${c.id}`));
              toast.success("Column removed", c.name);
              await refresh();
            } catch (e) {
              toast.error("Column not removed", errorMessage(e));
            }
          })()}>
            <Trash2 className="size-4" />Delete column
          </MenuItem>
        </Menu>
      </span>
    ),
    meta: { label: c.name },
    cell: ({ row }) => {
      const cell = row.original.columns[c.id];
      if (!cell) return <span className="text-muted">Not run</span>;
      if (cell.error) return <span className="text-danger" title={cell.error}>Error: {cell.error}</span>;
      return <span title={String(cell.value ?? "")}>{String(cell.value ?? "")}</span>;
    },
  }));
  const columns: ColumnDef<Row>[] = [
    { id: "name", header: "Lead", enableHiding: false, meta: { className: "sticky left-0 bg-surface" }, cell: ({ row }) =>
      <NameCell name={leadName(row.original)}><Link to={`${base}/leads/${row.original.id}`} className="font-medium text-accent hover:underline">{leadName(row.original)}</Link></NameCell> },
    { id: "company", header: "Company", cell: ({ row }) => row.original.company?.name ?? "–" },
    { id: "email", header: "Email", meta: { className: "max-w-[28rem]" }, cell: ({ row: { original: l } }) => (l.contact?.email
      ? <EmailWithStatus email={l.contact.email} status={l.contact.email_status} />
      : <span className="text-muted">Missing</span>) },
    { id: "phone", header: "Phone", cell: ({ row }) => row.original.contact?.phone || <span className="text-muted">Missing</span> },
    { id: "title", header: "Job title", cell: ({ row }) => row.original.contact?.job_title || <span className="text-muted">Missing</span> },
    { id: "status", header: "Status", cell: ({ row }) => <LeadStatusBadge status={row.original.status} /> },
    ...custom,
  ];
  return (
    <>
      <PageHeader title="Enrichment" description="Fill missing contact and company data, and add computed columns."
        actions={<>
          <Button asChild><Link to={`${base}/enrichment/runs`}>Run history</Link></Button>
          <ColumnDialog fields={defs.data?.fields ?? []} onCreated={refresh} />
          <Button variant="primary" permission="enrichment.run" disabledReason={!list ? "Choose a list, or select leads in the table." : undefined}
            onClick={() => setScope({ lead_list_id: String(list) })}>Enrich whole list</Button>
        </>} />
      <DataTable label="Enrichment grid" columns={columns} rows={rows.data?.data} meta={rows.data?.meta} state={table}
        getRowId={(r) => r.id} storageKey="enrichment" searchPlaceholder={list ? undefined : "Search name, email, company"}
        loading={rows.isPending} fetching={rows.isFetching} error={rows.error ?? defs.error} onRetry={() => void refresh()}
        toolbar={
          <select aria-label="List" className={cn(controlStyles, "h-9 w-auto min-w-0 max-w-full")} value={table.filters.list ?? ""}
            onChange={(e) => setSearch(e.target.value ? { list: e.target.value } : {})}>
            <option value="">All leads</option>
            {lists.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        }
        bulkActions={(ids, clear) => <>
          <Button size="sm" variant="primary" permission="enrichment.run" onClick={() => setScope({ lead_ids: ids })}>Enrich selected</Button>
          {(defs.data?.columns ?? []).map((c) => (
            <Button key={c.id} size="sm" permission="enrichment.run" onClick={() => setPending({ column: c, ids, clear })}>Run {c.name}</Button>
          ))}
        </>}
        empty={{ title: list ? "This list is empty" : "No leads to enrich", description: "Import or add leads first.",
          action: <Button asChild><Link to={`${base}/import`}>Import leads</Link></Button> }} />
      {scope && <RunDialog scope={scope} open onOpenChange={(v) => !v && setScope(undefined)} />}
      {pending && (
        <ConfirmDialog open onOpenChange={(v) => !v && setPending(undefined)} title={`Run ${pending.column.name}?`} confirmLabel="Run column"
          consequence={<p>{pending.column.kind === "ai" ? "An AI model writes a value for each lead and may use your token allowance."
            : pending.column.kind === "http" ? "Lead values are sent to the outside address configured for this column."
              : "Values are computed from data you already have. No cost."}</p>}
          facts={[["Leads", formatNumber(pending.ids.length)]]}
          onConfirm={async () => {
            await runColumn(pending.column, pending.ids);
            pending.clear();
          }} />
      )}
    </>
  );
}
