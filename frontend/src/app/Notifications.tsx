import * as Popover from "@radix-ui/react-popover";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Button, EmptyState, ErrorState, LoadingBlock } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import { safeNext, workspaceHref } from "./paths";

interface Inbox {
  unread: number;
  items: { id: string; kind: string; title: string; body: string; link: string; read: boolean; created_at: string }[];
}

/** Server links are app-relative ("leads") or absolute paths; anything else is ignored. */
const target = (workspaceId: string, link: string) => {
  if (!link || /^[a-z][a-z0-9+.-]*:|^\/\//i.test(link)) return null;
  return link.startsWith("/app/") ? safeNext(link) : workspaceHref(workspaceId, link.replace(/^\//, ""));
};

export function Notifications() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const key = ["ws", ws.id, "notifications"];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<Inbox>(wsPath(ws.id, "notifications"), undefined, signal),
    refetchInterval: 60_000,
  });
  const markRead = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, "notifications")),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  const unread = query.data?.unread ?? 0;

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon" className="relative"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}>
          <Bell />
          {unread > 0 && (
            <span aria-hidden className="tabular absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-accent px-1 text-[10px] leading-4 text-on-accent">
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} collisionPadding={8}
          className="anim-pop z-50 w-[min(360px,calc(100vw-16px))] rounded-panel border border-line bg-surface shadow-overlay">
          <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
            <h2 className="text-base">Notifications</h2>
            {unread > 0 && <Button variant="link" size="sm" onClick={() => markRead.mutate()}>Mark all as read</Button>}
          </div>
          <div className="max-h-[60vh] overflow-y-auto">
            {query.isPending ? <div className="px-4"><LoadingBlock rows={3} /></div>
              : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
              : query.data.items.length === 0
                ? <EmptyState title="Nothing new" description="Replies, warnings and finished runs appear here." />
                : (
                  <ul>
                    {query.data.items.map((n) => {
                      const to = target(ws.id, n.link);
                      const body = (
                        <>
                          <span className={cn("block", !n.read && "font-semibold")}>{n.title}</span>
                          {n.body && <span className="block text-muted">{n.body}</span>}
                          <span className="block text-xs text-muted">{formatDateTime(n.created_at)}</span>
                        </>
                      );
                      return (
                        <li key={n.id} className={cn("border-b border-line last:border-0", !n.read && "bg-accent-soft/60")}>
                          {to
                            ? <Link to={to} onClick={() => setOpen(false)} className="block px-4 py-2.5 hover:bg-paper">{body}</Link>
                            : <div className="px-4 py-2.5">{body}</div>}
                        </li>
                      );
                    })}
                  </ul>
                )}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
