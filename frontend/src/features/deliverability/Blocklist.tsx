import { useMutation, useQueryClient } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export interface BlocklistState {
  status?: "listed" | "clear" | "unknown";
  results?: { zone: string; target: string; status: "listed" | "clear" | "unknown"; stale?: boolean }[];
}

const TONE = { listed: "danger", clear: "success", unknown: "neutral" } as const;
const LABEL = { listed: "On a blocklist", clear: "Not listed", unknown: "Blocklists not all reachable" };

export function Blocklist({ id, domain, state, checkedAt }: { id: string; domain: string; state?: BlocklistState; checkedAt?: string | null }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const check = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, `domains/${id}/blocklist-check`), {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "deliverability"] }),
    onError: (e) => toast.error("Blocklists not checked", errorMessage(e)),
  });
  const listed = state?.results?.filter((r) => r.status === "listed") ?? [];
  const unanswered = [...new Set(state?.results?.filter((r) => r.status === "unknown").map((r) => r.zone))];
  return (
    <div className="flex w-full flex-wrap items-center gap-2 text-[13px]">
      {state?.status ? <Badge tone={TONE[state.status]}>{LABEL[state.status]}</Badge> : <span className="text-muted">Blocklists not checked yet</span>}
      {checkedAt && <span className="text-muted">Checked {formatDateTime(checkedAt)}</span>}
      <Button size="sm" variant="ghost" permission="deliverability.manage" loading={check.isPending}
        aria-label={`Check blocklists for ${domain}`} onClick={() => check.mutate()}>Check blocklists</Button>
      {listed.length > 0 && <p className="w-full text-danger">Listed by {listed.map((r) => `${r.zone} (${r.target})`).join(", ")}.</p>}
      {unanswered.length > 0 && <p className="w-full text-muted">No usable answer from {unanswered.join(", ")}.</p>}
    </div>
  );
}
