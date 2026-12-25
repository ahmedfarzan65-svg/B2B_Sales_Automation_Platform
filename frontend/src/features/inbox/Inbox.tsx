import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useRef, type KeyboardEvent } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, controlStyles, EmptyState, ErrorState, LoadingBlock, PageHeader, useTableState } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, humanize } from "@/lib/format";
import { CannedDialog } from "./CannedDialog";
import { ThreadPane } from "./ThreadPane";
import { CLASS_TONE, REPLY_CLASSES, sender, type Thread } from "./types";

const FILTERS = ["view", "classification", "assignee", "unread", "date_from", "date_to"] as const;

export default function Inbox() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const { search } = useLocation();
  const { threadId: fromPath } = useParams();
  const [params] = useSearchParams();
  // Notification links use ?thread=<id>.
  const threadId = fromPath ?? params.get("thread") ?? undefined;
  const table = useTableState({ filterKeys: FILTERS, pageSize: 25 });
  const list = useQuery({
    queryKey: ["ws", ws.id, "inbox", "list", table.params],
    queryFn: ({ signal }) => api.list<Thread>(wsPath(ws.id, "inbox/threads"), table.params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: 30_000,
  });
  const counts = useQuery({
    queryKey: ["ws", ws.id, "inbox", "counts"],
    queryFn: ({ signal }) => api.get<{ unread: number; review: number }>(wsPath(ws.id, "inbox/counts"), undefined, signal),
    refetchInterval: 30_000,
  });
  const listRef = useRef<HTMLUListElement>(null);
  const root = `/app/w/${ws.id}/inbox`;
  const linkQuery = (() => {
    const p = new URLSearchParams(search);
    p.delete("thread");
    return p.size ? `?${p}` : "";
  })();
  const threads = list.data?.data ?? [];
  const meta = list.data?.meta;
  const set = (key: string, value: string) => table.set({ filters: { ...table.filters, [key]: value } });
  const narrowed = Boolean(table.q) || Object.keys(table.filters).length > 0;

  function arrows(e: KeyboardEvent) {
    const step = e.key === "ArrowDown" || e.key === "j" ? 1 : e.key === "ArrowUp" || e.key === "k" ? -1 : 0;
    if (!step) return;
    const links = [...(listRef.current?.querySelectorAll("a") ?? [])];
    const i = links.indexOf(document.activeElement as HTMLAnchorElement);
    const next = links[Math.min(links.length - 1, Math.max(0, i + step))];
    if (next) {
      e.preventDefault();
      next.focus();
      next.click();
    }
  }

  const select = (key: string, label: string, options: [string, string][]) => (
    <select aria-label={label} className={cn(controlStyles, "h-8 w-auto max-w-full text-[13px]")} value={table.filters[key] ?? ""}
      onChange={(e) => set(key, e.target.value)}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );

  return (
    <>
      <PageHeader title="Inbox"
        description={counts.data ? `${counts.data.unread} unread · ${counts.data.review} waiting for review` : "Replies from all connected mailboxes."}
        actions={<><Button asChild><Link to={`/app/w/${ws.id}/review`}>Review queue</Link></Button><CannedDialog /></>} />
      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
        <section aria-label="Conversations" className={cn("min-w-0 self-start rounded-panel border border-line bg-surface", threadId && "hidden lg:block")}>
          <div className="flex flex-col gap-2 border-b border-line p-3">
            <input type="search" aria-label="Search conversations" placeholder="Search sender, subject or text" className={cn(controlStyles, "h-9")}
              value={table.q} onChange={(e) => table.set({ q: e.target.value })} />
            <div className="flex flex-wrap gap-2">
              {select("view", "View", [["", "Open"], ["snoozed", "Snoozed"], ["all", "All"]])}
              {select("classification", "Classification", [["", "Any class"], ...REPLY_CLASSES.map((c): [string, string] => [c, humanize(c)])])}
              {select("assignee", "Assigned to", [["", "Anyone"], ["me", "Me"], ["none", "Nobody"]])}
              {select("unread", "Read state", [["", "Read and unread"], ["true", "Unread"], ["false", "Read"]])}
            </div>
            <div className="flex flex-wrap gap-2">
              <label className="flex items-center gap-1.5 text-[13px] text-muted">From
                <input type="date" className={cn(controlStyles, "h-8 w-auto")} value={table.filters.date_from ?? ""} onChange={(e) => set("date_from", e.target.value)} /></label>
              <label className="flex items-center gap-1.5 text-[13px] text-muted">To
                <input type="date" className={cn(controlStyles, "h-8 w-auto")} value={table.filters.date_to ?? ""} onChange={(e) => set("date_to", e.target.value)} /></label>
            </div>
          </div>
          {list.isPending ? <div className="p-3"><LoadingBlock label="Loading conversations" /></div>
            : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} />
              : threads.length === 0 ? (
                narrowed
                  ? <EmptyState title="Nothing matches" action={<Button onClick={() => void navigate(root)}>Clear filters</Button>} />
                  : <EmptyState title="No replies yet" description="Replies to your campaigns appear here."
                      action={<Button asChild><Link to={`/app/w/${ws.id}/campaigns`}>View campaigns</Link></Button>} />
              ) : (
                // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions
                <ul ref={listRef} onKeyDown={arrows} className="max-h-[68vh] overflow-y-auto">
                  {threads.map((t) => (
                    <li key={t.id} className="border-b border-line last:border-0">
                      <Link to={`${root}/${t.id}${linkQuery}`} aria-current={t.id === threadId || undefined}
                        className={cn("block border-l-[3px] px-3 py-2.5 hover:bg-paper focus-visible:-outline-offset-2", t.id === threadId ? "border-l-accent bg-accent-soft" : "border-l-transparent")}>
                        <span className="flex justify-between gap-2">
                          <span className={cn("min-w-0 truncate", t.unread && "font-semibold")}>
                            {t.unread && <span className="mr-1.5 inline-block size-2 rounded-full bg-accent" aria-label="Unread" role="img" />}
                            {sender(t)}
                          </span>
                          <span className="shrink-0 text-xs text-muted">{formatDate(t.last_message_at)}</span>
                        </span>
                        <span className="block truncate text-[13px] text-muted">{t.subject || "(no subject)"}</span>
                        <span className="mt-1 flex flex-wrap gap-1.5">
                          {t.classification && <Badge tone={CLASS_TONE[t.classification]}>{humanize(t.classification)}</Badge>}
                          {t.needs_review && <Badge tone="warning">Review</Badge>}
                          {t.assignee && <Badge>{t.assignee.name}</Badge>}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
          {meta && meta.pages > 1 && (
            <nav aria-label="Pages" className="flex items-center justify-between border-t border-line p-2">
              <Button size="sm" variant="ghost" disabled={meta.page <= 1} onClick={() => table.set({ page: meta.page - 1 })}><ChevronLeft />Previous</Button>
              <span className="text-[13px] text-muted">Page {meta.page} of {meta.pages}</span>
              <Button size="sm" variant="ghost" disabled={meta.page >= meta.pages} onClick={() => table.set({ page: meta.page + 1 })}>Next<ChevronRight /></Button>
            </nav>
          )}
        </section>
        <section className={cn("min-w-0 self-start rounded-panel border border-line bg-surface", !threadId && "hidden lg:block")}>
          {threadId ? (
            <>
              <div className="border-b border-line p-2 lg:hidden">
                <Button asChild size="sm" variant="ghost"><Link to={`${root}${linkQuery}`}><ChevronLeft />All conversations</Link></Button>
              </div>
              <ThreadPane key={threadId} threadId={threadId} />
            </>
          ) : <EmptyState title="Select a conversation" description="Use the arrow keys or J and K to move through the list." />}
        </section>
      </div>
    </>
  );
}
