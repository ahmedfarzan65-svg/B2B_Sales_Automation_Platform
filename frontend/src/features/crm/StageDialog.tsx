import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, controlStyles, Dialog, FormError } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { Pipeline, Stage } from "./types";

const KINDS = [["open", "Open"], ["won", "Won"], ["lost", "Lost"]] as const;

export function StageDialog({ pipeline }: { pipeline: Pipeline }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const action = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSettled: () => qc.invalidateQueries({ queryKey: ["ws", ws.id] }),
  });
  const stages = [...pipeline.stages].sort((a, b) => a.sort_order - b.sort_order);
  const patch = (s: Stage, body: Record<string, string>) =>
    action.mutate(() => api.patch(wsPath(ws.id, `stages/${s.id}`), body));
  const reorder = (i: number, by: number) => {
    const ids = stages.map((s) => s.id);
    [ids[i], ids[i + by]] = [ids[i + by]!, ids[i]!];
    action.mutate(() => api.post(wsPath(ws.id, `pipelines/${pipeline.id}/reorder`), { stage_ids: ids }));
  };
  const add = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    action.mutate(async () => {
      await api.post(wsPath(ws.id, `pipelines/${pipeline.id}/stages`), { name: name.trim() });
      setName("");
    });
  };

  return (
    <Dialog title={`Stages in ${pipeline.name}`} description="Order, name and win probability drive the forecast. A stage with deals cannot be deleted."
      className="max-w-2xl" trigger={<Button permission="crm.write">Edit stages</Button>}>
      <FormError message={action.isError ? errorMessage(action.error) : undefined} />
      <ul className="mt-2 flex flex-col gap-2">
        {stages.map((s, i) => (
          <li key={`${s.id}:${s.name}:${s.probability}`} className="flex flex-wrap items-center gap-2 border-b border-line pb-2">
            <input aria-label={`Name of stage ${i + 1}`} defaultValue={s.name} maxLength={80} className={cn(controlStyles, "h-9 w-auto flex-1 basis-40")}
              onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== s.name) patch(s, { name: v }); }} />
            <label className="flex items-center gap-1 text-[13px]">
              <input type="number" min={0} max={100} aria-label={`Win probability of ${s.name}, percent`} defaultValue={Number(s.probability)} className={cn(controlStyles, "h-9 w-20")}
                onBlur={(e) => { if (e.target.value !== "" && Number(e.target.value) !== Number(s.probability)) patch(s, { probability: e.target.value }); }} />%
            </label>
            <select aria-label={`Type of ${s.name}`} value={s.kind} className={cn(controlStyles, "h-9 w-auto")} onChange={(e) => patch(s, { kind: e.target.value })}>
              {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
            <Button size="icon" variant="ghost" aria-label={`Move ${s.name} earlier`} disabled={i === 0 || action.isPending} onClick={() => reorder(i, -1)}><ArrowUp /></Button>
            <Button size="icon" variant="ghost" aria-label={`Move ${s.name} later`} disabled={i === stages.length - 1 || action.isPending} onClick={() => reorder(i, 1)}><ArrowDown /></Button>
            <Button size="icon" variant="ghost" aria-label={`Delete ${s.name}`} disabled={action.isPending}
              onClick={() => action.mutate(() => api.delete(wsPath(ws.id, `stages/${s.id}`)))}><Trash2 /></Button>
          </li>
        ))}
      </ul>
      <form onSubmit={add} className="mt-4 flex flex-wrap gap-2">
        <input aria-label="New stage name" value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="New stage name" className={cn(controlStyles, "h-9 flex-1 basis-40")} />
        <Button type="submit" variant="primary" loading={action.isPending}>Add stage</Button>
      </form>
    </Dialog>
  );
}
