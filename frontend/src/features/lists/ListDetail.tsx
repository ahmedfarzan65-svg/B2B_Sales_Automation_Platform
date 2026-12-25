import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, DataTable, ErrorState, LoadingBlock, PageHeader, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { BulkActions } from "../leads/BulkActions";
import { leadColumns } from "../leads/columns";
import type { Lead, LeadList } from "../prospecting/types";
import { ListForm } from "./ListForm";

export default function ListDetail() {
  const ws = useWorkspace();
  const { listId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const table = useTableState({ defaultOrdering: "-score", pageSize: 100 });
  const list = useQuery({
    queryKey: ["ws", ws.id, "lists", listId],
    queryFn: ({ signal }) => api.get<LeadList>(wsPath(ws.id, `lists/${listId}`), undefined, signal),
  });
  const leads = useQuery({
    queryKey: ["ws", ws.id, "lists", listId, "leads", table.params],
    queryFn: ({ signal }) => api.list<Lead>(wsPath(ws.id, `lists/${listId}/leads`), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const [exporting, setExporting] = useState(false);
  if (list.isPending) return <LoadingBlock rows={8} />;
  if (list.error) return <ErrorState error={list.error} onRetry={() => void list.refetch()} />;
  const l = list.data;
  const exportCsv = async () => {
    setExporting(true);
    try {
      await api.download(wsPath(ws.id, `lists/${l.id}/export`), "list.csv");
    } catch (e) {
      toast.error("Export failed", errorMessage(e));
    } finally {
      setExporting(false);
    }
  };
  const rows = leads.data?.data;
  return (
    <>
      <PageHeader title={l.name} back={{ to: `${base}/lists`, label: "Lists" }}
        description={<>{l.list_type === "dynamic" ? "Dynamic list" : "Static list"} · {formatNumber(l.lead_count)} leads{" "}
          {l.flagged_purchased && <Badge tone="warning">Purchased data</Badge>}</>}
        actions={<>
          <Button asChild permission="enrichment.run"><Link to={`${base}/enrichment?list=${l.id}`}>Enrich list</Link></Button>
          <Button permission="analytics.export" loading={exporting} onClick={() => void exportCsv()}><Download />Export</Button>
          <ListForm list={l} trigger={<Button permission="lists.write">Edit</Button>} onSaved={() => qc.invalidateQueries({ queryKey: ["ws", ws.id] })} />
          <ConfirmDialog danger title={`Delete ${l.name}?`} confirmLabel="Delete list"
            consequence={<p>The leads stay. A list used by a campaign cannot be deleted.</p>}
            trigger={<Button variant="ghost" permission="lists.write">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `lists/${l.id}`));
              toast.success("List deleted");
              await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
              await navigate(`${base}/lists`);
            }} />
        </>} />
      <DataTable label="Leads in list" columns={leadColumns(base)} rows={rows} meta={leads.data?.meta} state={table}
        getRowId={(r) => r.id} storageKey="list-leads" searchPlaceholder="Search this list"
        loading={leads.isPending} fetching={leads.isFetching} error={leads.error} onRetry={() => void leads.refetch()}
        bulkActions={(ids, clear) => <BulkActions ids={ids} rows={rows ?? []} clear={clear} listId={l.id} listType={l.list_type} />}
        empty={l.list_type === "dynamic"
          ? { title: "Nothing matches the filter", description: "Edit the filter or import more leads." }
          : { title: "This list is empty", description: "Select leads and choose Add to list.",
            action: <Button asChild><Link to={`${base}/leads`}>Choose leads</Link></Button> }} />
    </>
  );
}
