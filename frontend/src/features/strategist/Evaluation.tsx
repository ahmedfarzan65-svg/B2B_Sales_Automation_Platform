import { useQuery } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { ErrorState, FigureStrip, LoadingBlock, PageHeader, StatFigure } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatNumber } from "@/lib/format";

interface Summary {
  runs: Record<"queued" | "running" | "completed" | "failed" | "cancelled", number>;
  success_rate: number | null;
  expert_ratings: number;
  average_rating: number | null;
  blocked_actions: number;
  flagged_content: number;
  undone_actions: number;
  spend_this_month: number;
}

export default function Evaluation() {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "strategist", "evaluation"],
    queryFn: ({ signal }) => api.get<Summary>(wsPath(ws.id, "strategist/evaluation"), undefined, signal),
  });
  const d = query.data;
  return (
    <>
      <PageHeader title="Evaluation" description="How the strategist has performed on this workspace, from real use." />
      {query.isPending ? <LoadingBlock rows={4} />
        : query.isError || !d ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : (
          <div className="flex flex-col gap-6">
            <section>
              <h2 className="mb-2 text-lg">Task success</h2>
              <FigureStrip>
                <StatFigure label="Success rate" value={d.success_rate == null ? "–" : `${d.success_rate}%`} note="Completed out of finished runs" />
                <StatFigure label="Completed" value={d.runs.completed} />
                <StatFigure label="Failed" value={d.runs.failed} />
                <StatFigure label="Average rating" value={d.average_rating == null ? "–" : `${d.average_rating} of 5`} note={`${formatNumber(d.expert_ratings)} ratings`} />
              </FigureStrip>
            </section>
            <section>
              <h2 className="mb-2 text-lg">Guardrails and cost</h2>
              <FigureStrip>
                <StatFigure label="Blocked actions" value={d.blocked_actions} />
                <StatFigure label="Flagged content" value={d.flagged_content} note="Text that read like instructions" />
                <StatFigure label="Undone actions" value={d.undone_actions} />
                <StatFigure label="Spend this month (USD)" value={d.spend_this_month} />
              </FigureStrip>
            </section>
          </div>
        )}
    </>
  );
}
