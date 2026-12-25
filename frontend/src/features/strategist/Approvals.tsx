import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import {
  Button, controlStyles, EmptyState, ErrorState, LoadingBlock, PageHeader, useTableState,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { ApprovalCard } from "./ApprovalCard";
import type { Approval } from "./types";

export default function Approvals() {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["status"], pageSize: 20 });
  const status = table.filters.status ?? "pending";
  const query = useQuery({
    queryKey: ["ws", ws.id, "approvals", status, table.page],
    queryFn: ({ signal }) => api.list<Approval>(wsPath(ws.id, "approvals"), { status: status === "all" ? "" : status, page: table.page, page_size: 20 }, signal),
    placeholderData: keepPreviousData,
  });
  const meta = query.data?.meta;
  return (
    <>
      <PageHeader title="Approval queue" description="Changes the strategist proposed. Nothing here happens until a person approves it. Requests expire after 7 days."
        actions={
          <select aria-label="Status" value={status} onChange={(e) => table.set({ filters: { status: e.target.value } })} className={cn(controlStyles, "h-9 w-auto")}>
            {["pending", "executed", "rejected", "expired", "failed", "all"].map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
          </select>
        } />
      {query.isPending ? <LoadingBlock rows={6} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.data.length === 0 ? (
          <EmptyState title={status === "pending" ? "Nothing waiting for approval" : "No requests here"} description="Start a supervised run to get proposals."
            action={<Button asChild variant="primary"><Link to={workspaceHref(ws.id, "strategist")}>Go to the strategist</Link></Button>} />
        ) : (
          <div className="flex max-w-4xl flex-col gap-4">
            {query.data.data.map((a) => <ApprovalCard key={a.id} approval={a} />)}
            {meta && meta.pages > 1 && (
              <nav aria-label="Approval pages" className="flex items-center gap-3">
                <Button size="sm" disabled={meta.page <= 1} onClick={() => table.set({ page: meta.page - 1 })}>Previous</Button>
                <span className="text-muted">Page {formatNumber(meta.page)} of {formatNumber(meta.pages)}</span>
                <Button size="sm" disabled={meta.page >= meta.pages} onClick={() => table.set({ page: meta.page + 1 })}>Next</Button>
              </nav>
            )}
          </div>
        )}
    </>
  );
}
