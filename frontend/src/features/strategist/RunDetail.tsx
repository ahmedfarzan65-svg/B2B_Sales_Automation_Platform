import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ErrorState, FigureStrip, FormError, LoadingBlock, PageHeader, Panel, SelectField, StatFigure, TextField,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { ActionList } from "./ActionList";
import { ApprovalCard } from "./ApprovalCard";
import { statusTone, type Action, type Approval, type Run } from "./types";

export default function RunDetail() {
  const { runId = "" } = useParams();
  const ws = useWorkspace();
  const back = { to: workspaceHref(ws.id, "strategist"), label: "Strategist" };
  const query = useQuery({
    queryKey: ["ws", ws.id, "strategist", "run", runId],
    queryFn: ({ signal }) => api.get<Run & { actions: Action[]; approvals: Approval[] }>(wsPath(ws.id, `strategist/runs/${runId}`), undefined, signal),
    refetchInterval: (q) => (q.state.data && ["queued", "running"].includes(q.state.data.status) ? 2500 : false),
  });
  if (query.isPending) return <><PageHeader title="Run" back={back} /><LoadingBlock rows={6} /></>;
  if (query.isError) return <><PageHeader title="Run" back={back} /><ErrorState error={query.error} onRetry={() => void query.refetch()} /></>;
  const run = query.data;
  const working = run.status === "queued" || run.status === "running";

  return (
    <>
      <PageHeader title="Strategist run" description={run.goal} back={back} actions={<Badge tone={statusTone(run.status)}>{humanize(run.status)}</Badge>} />
      <FigureStrip className="mb-5">
        <StatFigure label="Autonomy" value={humanize(run.autonomy_tier)} />
        <StatFigure label="Spend (USD)" value={formatNumber(Number(run.spend))} note={`Cap ${formatNumber(Number(run.spend_cap))}`} />
        <StatFigure label="Record cap" value={run.data_cap} />
        <StatFigure label="Started" value={formatDateTime(run.created_at)} />
      </FigureStrip>
      {working && <p role="status" className="mb-5">The strategist is working. This page updates by itself.</p>}
      {!working && (
        <div className="flex flex-col gap-5">
          <Panel title="Summary" description={run.model_name ? `Model: ${run.model_name}` : undefined}>
            <p className="whitespace-pre-wrap break-words">{run.summary || "No summary was produced."}</p>
          </Panel>
          {run.suggestions.length > 0 && (
            <Panel title="Suggestions" flush>
              <ul>
                {run.suggestions.map((s, i) => (
                  <li key={i} className="border-b border-line px-5 py-3 last:border-0">
                    <p className="font-medium">{s.title}</p>
                    <p className="break-words">{s.detail}</p>
                    {s.evidence && <p className="break-words text-[13px] text-muted">Evidence: {s.evidence}</p>}
                  </li>
                ))}
              </ul>
            </Panel>
          )}
          {run.approvals.map((a) => <ApprovalCard key={a.id} approval={a} showGoal={false} />)}
          <Panel title="What it did" flush>
            {run.actions.length === 0 ? <p className="p-5 text-muted">No tools were used.</p> : <ActionList actions={run.actions} />}
          </Panel>
          {run.status === "completed" && <Rating runId={run.id} />}
        </div>
      )}
    </>
  );
}

function Rating({ runId }: { runId: string }) {
  const ws = useWorkspace();
  const [rating, setRating] = useState("4");
  const [comment, setComment] = useState("");
  const rate = useMutation({ mutationFn: () => api.post(wsPath(ws.id, `strategist/runs/${runId}/rating`), { rating: Number(rating), comment }) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    rate.mutate();
  };
  return (
    <Panel title="Rate this run" description="Ratings feed the evaluation view.">
      {rate.isSuccess ? <p role="status">Thank you. Your rating was recorded.</p> : (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <FormError message={rate.isError ? errorMessage(rate.error) : undefined} />
          <SelectField label="Usefulness" value={rating} onChange={(e) => setRating(e.target.value)}
            options={[["5", "5, very useful"], ["4", "4, useful"], ["3", "3, mixed"], ["2", "2, poor"], ["1", "1, unusable"]].map(([value, label]) => ({ value: value!, label: label! }))} />
          <TextField className="flex-1 basis-60" label="Comment (optional)" maxLength={500} value={comment} onChange={(e) => setComment(e.target.value)} />
          <Button type="submit" permission="strategist.run" loading={rate.isPending}>Send rating</Button>
        </form>
      )}
    </Panel>
  );
}
