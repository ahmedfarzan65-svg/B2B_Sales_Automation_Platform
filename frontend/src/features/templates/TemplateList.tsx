import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, DataTable, PageHeader, toast, useTableState } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Template } from "./mergeFields";

export const variantLabel = { manual: "Written by hand", ai_grounded: "AI, grounded", ai_ungrounded: "AI, ungrounded" } as const;

export default function TemplateList() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const table = useTableState({ filterKeys: ["variant"] });
  const key = ["ws", ws.id, "templates"];
  const query = useQuery({
    queryKey: [...key, table.params],
    queryFn: ({ signal }) => api.list<Template>(wsPath(ws.id, "templates"), table.params, signal),
  });
  const duplicate = useMutation({
    mutationFn: (t: Template) => api.post<Template>(wsPath(ws.id, "templates"),
      { name: `${t.name} (copy)`.slice(0, 140), subject: t.subject, body: t.body, variant: t.variant, claims: t.claims }),
    onSuccess: async () => {
      toast.success("Template duplicated");
      await qc.invalidateQueries({ queryKey: key });
    },
    onError: (e) => toast.error("Not duplicated", errorMessage(e)),
  });
  const href = (id: string) => `/app/w/${ws.id}/templates/${id}`;

  const columns: ColumnDef<Template>[] = [
    { id: "name", header: "Name", enableHiding: false, cell: ({ row: { original: t } }) =>
      <Link to={href(t.id)} className="font-medium text-accent hover:underline" onClick={(e) => e.stopPropagation()}>{t.name}</Link> },
    { id: "subject", header: "Subject", cell: ({ row }) => row.original.subject || <span className="text-muted">No subject</span> },
    { id: "variant", header: "Source", cell: ({ row }) => <Badge>{variantLabel[row.original.variant]}</Badge> },
    { id: "spam", header: "Spam risk", meta: { align: "right" }, cell: ({ row }) => Math.round(Number(row.original.spam_score)) },
    { id: "updated", header: "Updated", cell: ({ row }) => formatDate(row.original.updated_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right", className: "max-w-none" },
      cell: ({ row: { original: t } }) => (
        <span className="inline-flex gap-1" onClick={(e) => e.stopPropagation()} role="presentation">
          <Button size="sm" variant="ghost" permission="campaigns.write" onClick={() => duplicate.mutate(t)}>Duplicate</Button>
          <ConfirmDialog danger title={`Delete ${t.name}?`} confirmLabel="Delete template"
            consequence={<p>Sequence steps that use this template will fail validation until you give them a new message.</p>}
            trigger={<Button size="sm" variant="ghost" permission="campaigns.write">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `templates/${t.id}`));
              toast.success("Template deleted");
              await qc.invalidateQueries({ queryKey: key });
            }} />
        </span>
      ) },
  ];

  const create = (
    <Button variant="primary" permission="campaigns.write" onClick={() => void navigate(`/app/w/${ws.id}/templates/new`)}>
      <Plus />New template
    </Button>
  );
  return (
    <>
      <PageHeader title="Templates" description="Reusable messages for sequences, with merge fields and a spam check." actions={create} />
      <DataTable label="Templates" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(t) => t.id} loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        searchPlaceholder="Search by name" onRowClick={(t) => void navigate(href(t.id))}
        filters={[{ key: "variant", label: "Source", options: Object.entries(variantLabel).map(([value, label]) => ({ value, label })) }]}
        empty={{ title: "No templates yet", description: "Write a message once and reuse it across campaigns.", action: create }} />
    </>
  );
}
