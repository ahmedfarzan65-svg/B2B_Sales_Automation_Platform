/** Stops every send and strategist action on the platform (FR-ADM-04). */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button, ConfirmDialog, ErrorState, LoadingBlock, PageHeader, Panel, TextField, Badge, toast } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { useAdminReason } from "./shared";

interface State { active: boolean; reason: string; at?: string }

export default function KillSwitch() {
  const qc = useQueryClient();
  const blocked = useAdminReason();
  const [reason, setReason] = useState("");
  const query = useQuery({ queryKey: ["platform", "kill-switch"], queryFn: ({ signal }) => api.get<State>("/platform/kill-switch", undefined, signal) });
  const set = async (active: boolean) => {
    if (active && !reason.trim()) throw new Error("Give a reason.");
    await api.post("/platform/kill-switch", { active, reason: reason.trim() });
    toast.success(active ? "All sending and strategist actions stopped" : "Sending resumed");
    setReason("");
    await qc.invalidateQueries({ queryKey: ["platform"] });
  };
  return (
    <>
      <PageHeader title="Kill switch" description="Stops all email sending and strategist actions in every workspace." />
      {query.isPending ? <LoadingBlock rows={3} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : (
          <Panel className="max-w-2xl" title="Current state" actions={<Badge tone={query.data.active ? "danger" : "success"}>{query.data.active ? "On: everything is stopped" : "Off: running normally"}</Badge>}>
            {query.data.active && <p className="mb-4">{query.data.reason} {query.data.at && <span className="text-muted">Since {formatDateTime(query.data.at)}.</span>}</p>}
            {query.data.active ? (
              <ConfirmDialog title="Resume sending?" confirmLabel="Resume sending" typeToConfirm="RESUME"
                consequence={<p>Queued emails and strategist actions start again in every workspace.</p>}
                trigger={<Button variant="primary" disabledReason={blocked}>Turn off kill switch</Button>} onConfirm={() => set(false)} />
            ) : (
              <ConfirmDialog danger title="Stop all sending?" confirmLabel="Stop everything" typeToConfirm="STOP ALL SENDING"
                consequence={
                  <div className="flex flex-col gap-3">
                    <p>Every workspace stops sending and every strategist action is refused until a platform admin turns this off.</p>
                    <TextField label="Reason" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
                  </div>
                }
                trigger={<Button variant="danger" disabledReason={blocked}>Turn on kill switch</Button>} onConfirm={() => set(true)} />
            )}
          </Panel>
        )}
    </>
  );
}
