import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Copy, Plus, Upload } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { NameCell } from "@/components/ui/NameCell";
import { useWorkspace } from "@/auth/workspace";
import { Button, DataTable, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, humanize } from "@/lib/format";
import { EmailBadge, Score } from "../prospecting/bits";
import { personName, type Contact } from "../prospecting/types";
import { opts } from "../prospecting/utils";
import { ContactForm } from "./ContactForm";

export default function Contacts() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const table = useTableState({ filterKeys: ["email_status", "has_email"], defaultOrdering: "-created_at" });
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "contacts", table.params],
    queryFn: ({ signal }) => api.list<Contact>(wsPath(ws.id, "contacts"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<Contact>[] = [
    { id: "name", header: "Name", enableHiding: false, meta: { sortKey: "last_name" }, cell: ({ row }) =>
      <NameCell name={personName(row.original)}><Link to={`${base}/contacts/${row.original.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-accent hover:underline">{personName(row.original)}</Link></NameCell> },
    { id: "company", header: "Company", cell: ({ row }) => row.original.company?.name ?? "–" },
    { id: "title", header: "Job title", cell: ({ row }) => row.original.job_title || "–" },
    { id: "email", header: "Email", meta: { sortKey: "email" }, cell: ({ row }) => row.original.email ?? "–" },
    { id: "status", header: "Email check", cell: ({ row }) => (row.original.email ? <EmailBadge status={row.original.email_status} /> : "–") },
    { id: "quality", header: "Data quality", cell: ({ row }) => <Score value={row.original.quality_score} label="Data quality" /> },
    { id: "created", header: "Added", meta: { sortKey: "created_at" }, cell: ({ row }) => formatDate(row.original.created_at) },
  ];
  const add = <ContactForm trigger={<Button variant="primary" permission="leads.write"><Plus />Add contact</Button>}
    onSaved={(c) => qc.invalidateQueries({ queryKey: ["ws", ws.id] }).then(() => navigate(`${base}/contacts/${c.id}`))} />;
  return (
    <>
      <PageHeader title="Contacts" description="People at your target companies."
        actions={<>
          <Button asChild><Link to={`${base}/contacts/duplicates`}><Copy />Find duplicates</Link></Button>
          <Button asChild permission="leads.import"><Link to={`${base}/import`}><Upload />Import</Link></Button>
          {add}
        </>} />
      <DataTable label="Contacts" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table}
        getRowId={(r) => r.id} storageKey="contacts" onRowClick={(r) => void navigate(`${base}/contacts/${r.id}`)}
        loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
        searchPlaceholder="Search name, email, company"
        filters={[
          { key: "email_status", label: "Email check", options: opts(["valid", "risky", "invalid", "unknown"], humanize) },
          { key: "has_email", label: "Has email", options: [{ value: "true", label: "Yes" }, { value: "false", label: "No" }] },
        ]}
        empty={{ title: "No contacts yet", description: "Add a person or import a list.", action: add }} />
    </>
  );
}
