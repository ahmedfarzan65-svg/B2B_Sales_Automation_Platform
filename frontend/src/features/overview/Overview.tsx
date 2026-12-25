import { useQuery } from "@tanstack/react-query";
import { CircleCheck, Circle } from "lucide-react";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { hasRoute } from "@/app/registry";
import { useWorkspace } from "@/auth/workspace";
import { Button, PageHeader, Panel, PipelineRibbon } from "@/components/ui";
import { api, wsPath, type Params } from "@/lib/api";

/** Record count from a list endpoint; null when it cannot be read. */
function useCount(path: string, params: Params = {}) {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "count", path, params],
    queryFn: async ({ signal }) => {
      const res = await api.list<unknown>(wsPath(ws.id, path), { ...params, page_size: 1 }, signal);
      return res.meta?.total ?? (Array.isArray(res.data) ? res.data.length : null);
    },
    retry: false,
  });
  return { count: query.data ?? null, loading: query.isPending };
}

export default function Overview() {
  const ws = useWorkspace();
  const icps = useCount("icps");
  const leads = useCount("leads");
  const verified = useCount("contacts", { email_status: "valid" });
  const contacted = useCount("leads", { status: "contacted" });
  const replied = useCount("leads", { status: "replied" });
  const deals = useCount("deals");
  const mailboxes = useCount("mailboxes");
  const link = (path: string) => (hasRoute(path) ? workspaceHref(ws.id, path) : undefined);

  const stages = [
    { key: "icp", label: "ICPs", ...icps, to: link("icps") },
    { key: "leads", label: "Leads", ...leads, to: link("leads") },
    { key: "verified", label: "Verified", ...verified, to: link("contacts") },
    { key: "contacted", label: "Contacted", ...contacted, to: link("leads") && `${link("leads")}?status=contacted` },
    { key: "replied", label: "Replied", ...replied, to: link("inbox") },
    { key: "deals", label: "Deals", ...deals, to: link("pipeline") },
  ];

  const setup = [
    { done: Boolean(ws.postal_address && ws.sender_identity), title: "Add your sender identity and postal address",
      why: "Every campaign email must say who sent it.", path: "settings/workspace", action: "Open settings" },
    { done: (icps.count ?? 0) > 0, title: "Describe your ideal customer", why: "Leads are scored against it.", path: "icps", action: "Create an ICP" },
    { done: (leads.count ?? 0) > 0, title: "Bring in leads", why: "Import a CSV or search companies.", path: "import", action: "Import leads" },
    { done: (mailboxes.count ?? 0) > 0, title: "Connect a mailbox", why: "Campaigns send from your own address.", path: "settings/mailboxes", action: "Connect mailbox" },
  ];
  const remaining = setup.filter((s) => !s.done).length;

  return (
    <>
      <PageHeader title="Overview" description={`Where ${ws.name} stands, from first fit to closed deal.`} />
      <PipelineRibbon stages={stages} animate />
      <Panel className="mt-6 max-w-3xl" flush
        title={remaining ? "Finish setting up" : "Setup complete"}
        description={remaining ? `${remaining} of ${setup.length} steps left` : "Your workspace is ready to send."}>
        <ul>
          {setup.map((s) => (
            <li key={s.title} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-3 last:border-0">
              {s.done
                ? <CircleCheck className="size-5 shrink-0 text-success" aria-label="Done" />
                : <Circle className="size-5 shrink-0 text-line-strong" aria-label="Not done" />}
              <div className="min-w-0 flex-1 basis-52">
                <p className="font-medium">{s.title}</p>
                <p className="text-muted">{s.why}</p>
              </div>
              {!s.done && hasRoute(s.path) && (
                <Button asChild size="sm"><Link to={workspaceHref(ws.id, s.path)}>{s.action}</Link></Button>
              )}
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
