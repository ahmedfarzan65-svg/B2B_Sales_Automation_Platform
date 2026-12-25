import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import {
  controlStyles, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, SelectField, SwitchField, toast,
} from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useAdminReason, useWorkspaceOptions } from "./shared";

interface FlagRow { workspace_id: string; key: string; enabled: boolean }

/** Keys the server reads, with the value used when no flag is stored. */
const KNOWN: [string, boolean, string][] = [
  ["strategist", true, "AI strategist runs"],
  ["strategist-autonomous", true, "Allow the autonomous tier"],
  ["strategist-weekly-audit", true, "Weekly strategist audit"],
  ["weekly_summary", true, "Weekly summary email"],
];

export default function Flags() {
  const qc = useQueryClient();
  const blocked = useAdminReason();
  const [q, setQ] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const workspaces = useWorkspaceOptions(q);
  const flags = useQuery({
    queryKey: ["platform", "flags", workspaceId],
    queryFn: ({ signal }) => api.get<FlagRow[]>("/platform/feature-flags", { workspace_id: workspaceId }, signal),
    enabled: Boolean(workspaceId),
  });
  const set = useMutation({
    mutationFn: (v: { key: string; enabled: boolean }) => api.patch("/platform/feature-flags", { workspace_id: workspaceId, ...v }),
    onSuccess: () => toast.success("Flag saved"),
    onError: (e) => toast.error("Flag not saved", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["platform", "flags"] }),
  });
  const rows = new Map((flags.data ?? []).map((f) => [f.key, f.enabled]));
  const known = new Set(KNOWN.map(([k]) => k));
  const all: [string, boolean, string][] = [...KNOWN, ...[...rows.keys()].filter((k) => !known.has(k)).map((k): [string, boolean, string] => [k, false, k])];

  return (
    <>
      <PageHeader title="Feature flags" description="Turn capabilities on or off for one workspace." />
      <div className="mb-5 flex max-w-2xl flex-wrap items-end gap-3">
        <input type="search" aria-label="Search workspaces" placeholder="Search workspaces" value={q} onChange={(e) => setQ(e.target.value)} className={cn(controlStyles, "h-9 w-56")} />
        <SelectField className="min-w-56 flex-1" label="Workspace" value={workspaceId} onChange={(e) => setWorkspaceId(e.target.value)}
          options={[{ value: "", label: "Choose a workspace" }, ...(workspaces.data ?? []).map((w) => ({ value: w.id, label: w.name }))]} />
      </div>
      <Panel className="max-w-2xl">
        {!workspaceId ? <EmptyState className="p-0" title="Choose a workspace" description="Its flags appear here." />
          : flags.isPending ? <LoadingBlock rows={4} />
          : flags.isError ? <ErrorState error={flags.error} onRetry={() => void flags.refetch()} />
          : (
            <div className="flex flex-col gap-4">
              {blocked && <p className="text-muted">{blocked}</p>}
              {all.map(([key, fallback, label]) => (
                <SwitchField key={key} label={label} hint={`${key}${rows.has(key) ? "" : " (default)"}`} checked={rows.get(key) ?? fallback}
                  disabled={Boolean(blocked) || set.isPending} onCheckedChange={(enabled) => set.mutate({ key, enabled })} />
              ))}
              <p className="text-[13px] text-muted">Automatic action types (ai-auto-*) are chosen by each workspace in its strategist limits.</p>
            </div>
          )}
      </Panel>
    </>
  );
}
