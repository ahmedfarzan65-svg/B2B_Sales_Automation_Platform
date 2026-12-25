import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, humanize } from "@/lib/format";
import type { IcpSummary } from "../prospecting/utils";

type Row = IcpSummary & { website_url: string; created_at: string; source_type: string };

export default function IcpList() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const table = useTableState({ filterKeys: ["status"] });
  const query = useQuery({
    queryKey: ["ws", ws.id, "icps", table.params],
    queryFn: ({ signal }) => api.list<Row>(wsPath(ws.id, "icps"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const base = `/app/w/${ws.id}/icps`;
  const columns: ColumnDef<Row>[] = [
    { id: "name", header: "Name", enableHiding: false, cell: ({ row }) => (
      <Link to={`${base}/${row.original.id}`} className="font-medium text-accent hover:underline" onClick={(e) => e.stopPropagation()}>{row.original.name}</Link>
    ) },
    { id: "status", header: "Status", cell: ({ row: { original: r } }) =>
      <Badge tone={r.status === "active" ? "success" : "neutral"}>{humanize(r.status)}</Badge> },
    { id: "version", header: "Version", meta: { align: "right" }, cell: ({ row }) => row.original.current_version || "Draft" },
    { id: "source", header: "Built from", cell: ({ row }) => humanize(row.original.source_type) },
    { id: "created", header: "Created", cell: ({ row }) => formatDate(row.original.created_at) },
  ];
  const create = <Button asChild variant="primary" permission="icp.write"><Link to={`${base}/new`}><Plus />New ICP</Link></Button>;
  return (
    <>
      <PageHeader title="Ideal customer profiles" description="Who you sell to. Fit scores and lookalikes are measured against these." actions={create} />
      <DataTable label="ICPs" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(r) => r.id} onRowClick={(r) => void navigate(`${base}/${r.id}`)}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        searchPlaceholder="Search ICPs"
        filters={[{ key: "status", label: "Status", options: ["draft", "active", "archived"].map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No ICPs yet", description: "Describe your customers or give us your website and we draft one for you to edit.", action: create }} />
    </>
  );
}
