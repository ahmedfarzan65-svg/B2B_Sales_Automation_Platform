import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, formatNumber, humanize } from "@/lib/format";
import type { LeadList } from "../prospecting/types";
import { ListForm } from "./ListForm";

export default function Lists() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const table = useTableState();
  const base = `/app/w/${ws.id}/lists`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "lists", table.params],
    queryFn: ({ signal }) => api.list<LeadList>(wsPath(ws.id, "lists"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<LeadList>[] = [
    { id: "name", header: "Name", enableHiding: false, cell: ({ row }) =>
      <Link to={`${base}/${row.original.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-accent hover:underline">{row.original.name}</Link> },
    { id: "type", header: "Type", cell: ({ row }) => <Badge>{humanize(row.original.list_type)}</Badge> },
    { id: "leads", header: "Leads", meta: { align: "right" }, cell: ({ row }) => formatNumber(row.original.lead_count) },
    { id: "purchased", header: "Purchased data", cell: ({ row }) => (row.original.flagged_purchased ? <Badge tone="warning">Purchased</Badge> : "No") },
    { id: "created", header: "Created", cell: ({ row }) => formatDate(row.original.created_at) },
  ];
  const create = <ListForm trigger={<Button variant="primary" permission="lists.write"><Plus />New list</Button>}
    onSaved={(l) => qc.invalidateQueries({ queryKey: ["ws", ws.id] }).then(() => navigate(`${base}/${l.id}`))} />;
  return (
    <>
      <PageHeader title="Lists" description="Groups of leads for campaigns and enrichment." actions={create} />
      <DataTable label="Lists" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(r) => r.id} onRowClick={(r) => void navigate(`${base}/${r.id}`)} searchPlaceholder="Search lists"
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        empty={{ title: "No lists yet", description: "Create a list to target a group of leads.", action: create }} />
    </>
  );
}
