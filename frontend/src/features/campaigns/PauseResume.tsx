import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, ConfirmDialog, TextField, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import type { Campaign } from "./types";

export function PauseResume({ campaign, onDone, size = "md" }: {
  campaign: Pick<Campaign, "id" | "name" | "status">;
  onDone: () => unknown;
  size?: "sm" | "md";
}) {
  const ws = useWorkspace();
  const [reason, setReason] = useState("");
  const paused = campaign.status === "paused";
  if (!["running", "scheduled", "paused"].includes(campaign.status)) return null;
  return (
    <ConfirmDialog title={paused ? `Resume ${campaign.name}?` : `Pause ${campaign.name}?`}
      confirmLabel={paused ? "Resume campaign" : "Pause campaign"}
      consequence={paused
        ? <p>Waiting messages are queued again and go out inside the sending window.</p>
        : (
          <div className="flex flex-col gap-3">
            <p>No further messages are sent until you resume. Messages already handed to a mailbox are not recalled.</p>
            <TextField label="Reason (optional)" maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
        )}
      trigger={<Button size={size} permission="campaigns.send">{paused ? "Resume" : "Pause"}</Button>}
      onConfirm={async () => {
        await api.post(wsPath(ws.id, `campaigns/${campaign.id}/${paused ? "resume" : "pause"}`), paused ? {} : { reason: reason.trim() });
        toast.success(paused ? "Campaign resumed" : "Campaign paused");
        setReason("");
        await onDone();
      }} />
  );
}
