import { Badge, type Tone } from "@/components/ui";
import { humanize } from "@/lib/format";
import type { Run } from "./model";

const TONE: Record<Run["status"], Tone> = {
  queued: "neutral", running: "accent", completed: "success", partial: "warning", failed: "danger",
  cancelled: "neutral", budget_stopped: "warning",
};

export const RunBadge = ({ status }: { status: Run["status"] }) => <Badge tone={TONE[status]}>{humanize(status)}</Badge>;
