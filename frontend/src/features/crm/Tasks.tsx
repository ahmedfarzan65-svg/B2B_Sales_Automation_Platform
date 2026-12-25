import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, DataTable, PageHeader, toast, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { humanize } from "@/lib/format";
import { CompleteTask, DueText, KIND_LABEL, TaskDialog } from "./TaskParts";
import type { Task } from "./types";

export default function Tasks() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: ["status", "kind", "due", "assignee"], defaultOrdering: "due_at" });
  const query = useQuery({
    queryKey: ["ws", ws.id, "tasks", "list", table.params],
    queryFn: ({ signal }) => api.list<Task>(wsPath(ws.id, "tasks"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<Task>[] = [
    { id: "title", header: "Task", enableHiding: false, meta: { sortKey: "title" }, cell: ({ row }) => <span className="font-medium">{row.original.title}</span> },
    { id: "kind", header: "Type", cell: ({ row }) => KIND_LABEL[row.original.kind] },
    { id: "due", header: "Due", meta: { sortKey: "due_at" }, cell: ({ row }) => <DueText task={row.original} /> },
    { id: "assignee", header: "Assignee", cell: ({ row }) => row.original.assignee?.name ?? "Unassigned" },
    { id: "deal", header: "Deal", cell: ({ row }) => row.original.deal_id
      ? <Link className="text-accent hover:underline" to={workspaceHref(ws.id, `pipeline/deals/${row.original.deal_id}`)}>Open deal</Link> : "–" },
    { id: "status", header: "Status", cell: ({ row }) => <Badge tone={row.original.status === "done" ? "success" : row.original.status === "open" ? "accent" : "neutral"}>{humanize(row.original.status)}</Badge> },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" }, cell: ({ row: { original: t } }) => (
      <span className="inline-flex gap-1">
        {t.status === "open" && <CompleteTask task={t} />}
        <TaskDialog task={t} trigger={<Button size="sm" variant="ghost" permission="crm.write" aria-label={`Edit ${t.title}`}>Edit</Button>} />
        <ConfirmDialog danger title="Delete this task?" confirmLabel="Delete task" consequence={<p>{t.title} is removed permanently.</p>}
          trigger={<Button size="sm" variant="ghost" permission="crm.write" aria-label={`Delete ${t.title}`}>Delete</Button>}
          onConfirm={async () => {
            await api.delete(wsPath(ws.id, `tasks/${t.id}`));
            toast.success("Task deleted");
            await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
          }} />
      </span>
    ) },
  ];
  const opts = (o: Record<string, string>) => Object.entries(o).map(([value, label]) => ({ value, label }));
  const add = <TaskDialog trigger={<Button variant="primary" permission="crm.write"><Plus />New task</Button>} />;
  return (
    <>
      <PageHeader title="Tasks" description="Calls, LinkedIn steps and follow-ups, soonest first." actions={add} />
      <DataTable label="Tasks" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(t) => t.id}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        searchPlaceholder="Search tasks" storageKey="tasks"
        filters={[
          { key: "status", label: "Status", options: opts({ open: "Open", done: "Done", cancelled: "Cancelled" }) },
          { key: "kind", label: "Type", options: opts(KIND_LABEL) },
          { key: "due", label: "Due", options: opts({ overdue: "Overdue", today: "Today", week: "Next 7 days" }) },
          { key: "assignee", label: "Assignee", options: opts({ me: "Me" }) },
        ]}
        empty={{ title: "No tasks yet", description: "Add one here or from a deal.", action: add }} />
    </>
  );
}
