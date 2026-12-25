import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useUser } from "@/auth/session";
import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Button, ConfirmDialog, controlStyles, EmptyState, ErrorState, FigureStrip, FormError, LoadingBlock, PageHeader, Panel, StatFigure, TextareaField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, formatDateTime, formatMoney } from "@/lib/format";
import { DealDialog } from "./DealDialog";
import { appendMention, MentionMenu, mentionedToast } from "./Mentions";
import { usePipelines } from "./queries";
import { TaskDialog, TaskRow } from "./TaskParts";
import type { Activity, Deal, Note, Task } from "./types";

export default function DealDetail() {
  const { dealId = "" } = useParams();
  const ws = useWorkspace();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const pipelines = usePipelines();
  const [reason, setReason] = useState("");
  const base = workspaceHref(ws.id, "pipeline");
  const query = useQuery({
    queryKey: ["ws", ws.id, "deal", dealId],
    queryFn: ({ signal }) => api.get<Deal>(wsPath(ws.id, `deals/${dealId}`), undefined, signal),
  });
  const move = useMutation({
    mutationFn: (stageId: string) => api.patch(wsPath(ws.id, `deals/${dealId}/stage`), { stage_id: stageId, reason, expected_stage_id: query.data!.stage.id }),
    onSuccess: () => { toast.success("Stage changed"); setReason(""); },
    onError: (e) => toast.error("Stage not changed", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["ws", ws.id] }),
  });

  if (query.isPending) return <><PageHeader title="Deal" back={{ to: base, label: "Pipeline" }} /><LoadingBlock rows={6} /></>;
  if (query.isError) return <><PageHeader title="Deal" back={{ to: base, label: "Pipeline" }} /><ErrorState error={query.error} onRetry={() => void query.refetch()} /></>;
  const deal = query.data;
  const stages = pipelines.data?.find((p) => p.stages.some((s) => s.id === deal.stage.id))?.stages ?? [deal.stage];

  return (
    <>
      <PageHeader title={deal.name} description={deal.company.name} back={{ to: base, label: "Pipeline" }} actions={
        <>
          <DealDialog deal={deal} trigger={<Button permission="crm.write">Edit deal</Button>} />
          <MergeDeals deal={deal} />
          <ConfirmDialog danger title={`Delete ${deal.name}?`} confirmLabel="Delete deal"
            consequence={<p>The deal leaves the pipeline and forecast. This cannot be undone.</p>}
            trigger={<Button variant="ghost" permission="crm.write">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `deals/${deal.id}`));
              toast.success("Deal deleted");
              qc.removeQueries({ queryKey: ["ws", ws.id, "deal", deal.id] });
              await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
              void navigate(base);
            }} />
        </>
      } />
      <FigureStrip className="mb-5">
        <StatFigure label="Value" value={formatMoney(Number(deal.value), deal.currency)} />
        <StatFigure label="Win probability" value={`${Number(deal.stage.probability)}%`} />
        <StatFigure label="Expected close" value={formatDate(deal.close_date)} />
        <StatFigure label="Owner" value={deal.owner?.name ?? "Unassigned"} />
      </FigureStrip>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-5">
          <Panel title="Stage" description={`In ${deal.stage.name} since ${formatDate(deal.stage_changed_at)}`}>
            <div className="flex flex-wrap gap-2">
              <input aria-label="Reason for the move (optional)" placeholder="Reason for the move (optional)" value={reason} maxLength={300}
                onChange={(e) => setReason(e.target.value)} disabled={!ws.permissions.includes("crm.write")} className={cn(controlStyles, "h-9 flex-1 basis-52")} />
              <select aria-label="Stage" value={deal.stage.id} disabled={move.isPending || !ws.permissions.includes("crm.write")}
                onChange={(e) => move.mutate(e.target.value)} className={cn(controlStyles, "h-9 w-auto")}>
                {[...stages].sort((a, b) => a.sort_order - b.sort_order).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
          </Panel>
          <Notes dealId={deal.id} />
          <Timeline dealId={deal.id} />
        </div>
        <div className="flex min-w-0 flex-col gap-5">
          <Panel title="Contacts" flush>
            {deal.contacts.length === 0 ? <EmptyState title="No contacts" description="Use Edit deal to add the people involved." /> : (
              <ul>
                {deal.contacts.map((c) => (
                  <li key={c.id} className="border-b border-line px-5 py-2.5 last:border-0">
                    <p className="font-medium">{c.name}</p>
                    <p className="break-all text-muted">{c.email}</p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <DealTasks dealId={deal.id} />
        </div>
      </div>
    </>
  );
}

function MergeDeals({ deal }: { deal: Deal }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [picked, setPicked] = useState<string[]>([]);
  const query = useQuery({
    queryKey: ["ws", ws.id, "deals", "company", deal.company.id],
    queryFn: ({ signal }) => api.list<Deal>(wsPath(ws.id, "deals"), { company_id: deal.company.id, page_size: 100 }, signal),
  });
  const others = (query.data?.data ?? []).filter((d) => d.id !== deal.id);
  return (
    <ConfirmDialog title={`Merge deals into ${deal.name}`} confirmLabel="Merge deals" onOpenChange={() => setPicked([])}
      trigger={<Button permission="crm.write" disabledReason={!others.length ? `${deal.company.name} has no other deal to merge.` : undefined}>Merge</Button>}
      consequence={
        <div className="flex flex-col gap-3">
          <p>Contacts, tasks, notes and history move to this deal. Its name, stage and value stay as they are; values are not added together. The merged deals are deleted and this cannot be undone.</p>
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1 font-medium">Deals to merge in</legend>
            {others.map((d) => (
              <label key={d.id} className="flex items-center gap-2">
                <input type="checkbox" checked={picked.includes(d.id)}
                  onChange={(e) => setPicked((p) => (e.target.checked ? [...p, d.id] : p.filter((x) => x !== d.id)))} />
                <span className="min-w-0 break-words">{d.name}, {formatMoney(Number(d.value), d.currency)}, {d.stage.name}</span>
              </label>
            ))}
          </fieldset>
        </div>
      }
      onConfirm={async () => {
        if (!picked.length) throw new Error("Choose at least one deal.");
        await api.post(wsPath(ws.id, `deals/${deal.id}/merge`), { duplicate_ids: picked });
        toast.success("Deals merged");
        await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
      }} />
  );
}

function DealTasks({ dealId }: { dealId: string }) {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "tasks", "deal", dealId],
    queryFn: ({ signal }) => api.list<Task>(wsPath(ws.id, "tasks"), { deal_id: dealId, page_size: 50 }, signal),
  });
  return (
    <Panel title="Tasks" flush actions={<TaskDialog dealId={dealId} trigger={<Button size="sm" permission="crm.write">Add task</Button>} />}>
      {query.isPending ? <div className="p-5"><LoadingBlock rows={2} /></div>
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.data.length === 0 ? <EmptyState title="No tasks" description="Add the next step so this deal does not stall." />
        : <ul>{query.data.data.map((t) => <TaskRow key={t.id} task={t} />)}</ul>}
    </Panel>
  );
}

function Notes({ dealId }: { dealId: string }) {
  const ws = useWorkspace();
  const me = useUser();
  const qc = useQueryClient();
  const admin = useCan("workspace.configure");
  const canWrite = useCan("crm.write");
  const [body, setBody] = useState("");
  const query = useQuery({
    queryKey: ["ws", ws.id, "notes", dealId],
    queryFn: ({ signal }) => api.list<Note>(wsPath(ws.id, "notes"), { entity_type: "deal", entity_id: dealId, page_size: 100 }, signal),
  });
  const add = useMutation({
    mutationFn: () => api.post<{ mentioned?: string[] }>(wsPath(ws.id, "notes"), { entity_type: "deal", entity_id: dealId, body: body.trim() }),
    onSuccess: (note) => {
      setBody("");
      const who = mentionedToast(note?.mentioned);
      if (who) toast.success("Note saved", who);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (body.trim()) add.mutate();
  };
  return (
    <Panel title="Notes">
      {canWrite && (
        <form onSubmit={submit} className="mb-4 flex flex-col items-start gap-2">
          <FormError message={add.isError ? errorMessage(add.error) : undefined} />
          <TextareaField className="w-full" label="Add a note" rows={3} maxLength={10000} value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" size="sm" loading={add.isPending} disabled={!body.trim()}>Save note</Button>
            <MentionMenu onPick={(token) => setBody((b) => appendMention(b, token))} />
          </div>
        </form>
      )}
      {query.isPending ? <LoadingBlock rows={2} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.data.length === 0 ? <p className="text-muted">No notes yet. Record what was said after your next conversation.</p>
        : (
          <ul className="divide-y divide-line">
            {query.data.data.map((n) => (
              <li key={n.id} className="py-3">
                <p className="whitespace-pre-wrap break-words">{n.body}</p>
                <p className="mt-1 flex flex-wrap items-center gap-x-3 text-[13px] text-muted">
                  {n.author?.name ?? "System"}, {formatDateTime(n.created_at)}
                  {canWrite && (admin || n.author?.id === me.id) && (
                    <ConfirmDialog danger title="Delete this note?" confirmLabel="Delete note" consequence={<p>The note is removed for everyone.</p>}
                      trigger={<Button size="sm" variant="link">Delete</Button>}
                      onConfirm={async () => {
                        await api.delete(wsPath(ws.id, `notes/${n.id}`));
                        await qc.invalidateQueries({ queryKey: ["ws", ws.id, "notes", dealId] });
                      }} />
                  )}
                </p>
              </li>
            ))}
          </ul>
        )}
    </Panel>
  );
}

function Timeline({ dealId }: { dealId: string }) {
  const ws = useWorkspace();
  const [size, setSize] = useState(20);
  const query = useQuery({
    queryKey: ["ws", ws.id, "timeline", dealId, size],
    queryFn: ({ signal }) => api.list<Activity>(wsPath(ws.id, `timeline/deal/${dealId}`), { page_size: size }, signal),
    placeholderData: keepPreviousData,
  });
  return (
    <Panel title="Timeline">
      {query.isPending ? <LoadingBlock rows={3} />
        : query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        : query.data.data.length === 0 ? <p className="text-muted">Nothing has happened yet. Move the stage or add a note.</p>
        : (
          <>
            <ol className="ml-1 border-l border-line-strong">
              {query.data.data.map((a) => (
                <li key={a.id} className="relative pb-4 pl-4 last:pb-0">
                  <span aria-hidden className="absolute -left-[4.5px] top-1.5 size-2 rounded-full bg-accent" />
                  <p className="break-words">{a.summary}</p>
                  <p className="text-[13px] text-muted">{a.actor?.name ?? "System"}, {formatDateTime(a.occurred_at)}</p>
                </li>
              ))}
            </ol>
            {query.data.meta.total > query.data.data.length && size < 200 && (
              <Button size="sm" className="mt-3" onClick={() => setSize((s) => Math.min(s * 2, 200))}>Show more</Button>
            )}
          </>
        )}
    </Panel>
  );
}
