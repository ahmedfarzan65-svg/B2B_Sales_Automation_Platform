import type { ColumnDef } from "@tanstack/react-table";
import { Link } from "react-router";

import { formatDate, humanize } from "@/lib/format";
import { EmailBadge, LeadStatusBadge, Score } from "../prospecting/bits";
import { leadName, type Lead } from "../prospecting/types";

/** Shared by the lead grid and list contents. */
export const leadColumns = (base: string): ColumnDef<Lead>[] => [
  { id: "name", header: "Lead", enableHiding: false, cell: ({ row }) =>
    <Link to={`${base}/leads/${row.original.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-accent hover:underline">{leadName(row.original)}</Link> },
  { id: "company", header: "Company", meta: { sortKey: "company" }, cell: ({ row }) => row.original.company?.name ?? "–" },
  { id: "title", header: "Job title", cell: ({ row }) => row.original.contact?.job_title || "–" },
  { id: "email", header: "Email", cell: ({ row: { original: l } }) => (l.contact?.email
    ? <span className="inline-flex items-center gap-2">{l.contact.email}<EmailBadge status={l.contact.email_status} /></span> : "–") },
  { id: "status", header: "Status", meta: { sortKey: "status" }, cell: ({ row }) => <LeadStatusBadge status={row.original.status} /> },
  { id: "score", header: "Score", meta: { sortKey: "score" }, cell: ({ row }) => <Score value={row.original.score} /> },
  { id: "fit", header: "ICP fit", meta: { sortKey: "fit_score" }, cell: ({ row }) => <Score value={row.original.fit_score} label="ICP fit" /> },
  { id: "tags", header: "Tags", cell: ({ row }) => row.original.tags.join(", ") || "–" },
  { id: "owner", header: "Owner", cell: ({ row }) => row.original.owner?.name ?? "–" },
  { id: "source", header: "Source", cell: ({ row }) => humanize(row.original.source) },
  { id: "created", header: "Added", meta: { sortKey: "created_at" }, cell: ({ row }) => formatDate(row.original.created_at) },
];
