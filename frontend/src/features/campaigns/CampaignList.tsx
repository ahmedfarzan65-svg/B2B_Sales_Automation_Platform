import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, formatNumber, humanize } from "@/lib/format";
import { PauseResume } from "./PauseResume";
import { STATUS_TONE, type Campaign, type Summary } from "./types";

export default function CampaignList() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const table = useTableState({ filterKeys: ["status"], defaultOrdering: "-created_at" });
  const query = useQuery({
    queryKey: ["ws", ws.id, "campaigns", "list", table.params],
    queryFn: ({ signal }) => api.list<Campaign>(wsPath(ws.id, "campaigns"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const summaries = useQuery({
    queryKey: ["ws", ws.id, "campaigns", "summaries"],
    queryFn: ({ signal }) => api.get<Summary[]>(wsPath(ws.id, "campaigns/summaries"), undefined, signal),
  });
  const stats = new Map(summaries.data?.map((s) => [s.id, s]));
  const href = (id: string) => `/app/w/${ws.id}/campaigns/${id}`;
  const num = (id: string, key: "sent" | "replied" | "bounced") => (summaries.isPending ? "…" : formatNumber(stats.get(id)?.[key] ?? 0));

  const columns: ColumnDef<Campaign>[] = [
    { id: "name", header: "Name", enableHiding: false, meta: { sortKey: "name" }, cell: ({ row: { original: c } }) => (
      <Link to={href(c.id)} className="font-medium text-accent hover:underline" onClick={(e) => e.stopPropagation()}>{c.name}</Link>
    ) },
    { id: "status", header: "Status", meta: { sortKey: "status" }, cell: ({ row: { original: c } }) => (
      <span title={c.pause_reason || undefined} className="inline-flex items-center gap-2">
        <Badge tone={STATUS_TONE[c.status]}>{humanize(c.status)}</Badge>
        {c.pause_reason && <span className="truncate text-[13px] text-muted" title={c.pause_reason}>{c.pause_reason}</span>}
      </span>
    ) },
    { id: "sent", header: "Sent", meta: { align: "right" }, cell: ({ row }) => num(row.original.id, "sent") },
    { id: "replied", header: "Replied", meta: { align: "right" }, cell: ({ row }) => num(row.original.id, "replied") },
    { id: "bounced", header: "Bounced", meta: { align: "right" }, cell: ({ row }) => num(row.original.id, "bounced") },
    { id: "created", header: "Created", meta: { sortKey: "created_at" }, cell: ({ row }) => formatDate(row.original.created_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" },
      cell: ({ row: { original: c } }) => (
        <span onClick={(e) => e.stopPropagation()} role="presentation">
          <PauseResume campaign={c} size="sm" onDone={() => qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns"] })} />
        </span>
      ) },
  ];

  const create = (
    <Button variant="primary" permission="campaigns.write" onClick={() => void navigate(`/app/w/${ws.id}/campaigns/new`)}>
      <Plus />New campaign
    </Button>
  );
  return (
    <>
      <PageHeader title="Campaigns" description="Sequences sent from your connected mailboxes." actions={create} />
      <DataTable label="Campaigns" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(c) => c.id} loading={query.isPending} fetching={query.isFetching} error={query.error}
        onRetry={() => void query.refetch()} searchPlaceholder="Search by name" onRowClick={(c) => void navigate(href(c.id))}
        filters={[{ key: "status", label: "Status", options: Object.keys(STATUS_TONE).map((v) => ({ value: v, label: humanize(v) })) }]}
        empty={{ title: "No campaigns yet", description: "Create a campaign from a lead list and a sequence of steps.", action: create }} />
    </>
  );
}
