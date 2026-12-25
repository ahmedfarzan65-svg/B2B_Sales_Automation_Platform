import { useQueryClient } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, ConfirmDialog, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { statusTone, type Action } from "./types";

export function UndoButton({ action }: { action: Action }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  if (action.undone_at) return <span className="text-[13px] text-muted">Undone {formatDateTime(action.undone_at)}</span>;
  if (!action.can_undo) return null;
  return (
    <ConfirmDialog title="Undo this action?" confirmLabel="Undo action" consequence={<p>{humanize(action.tool_name)} is reversed. The record stays in the log.</p>}
      trigger={<Button size="sm" permission="strategist.approve" aria-label={`Undo ${humanize(action.tool_name)}`}>Undo</Button>}
      onConfirm={async () => {
        await api.post(wsPath(ws.id, `actions/${action.id}/undo`));
        toast.success("Action undone");
        await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
      }} />
  );
}

export function ActionDetails({ action }: { action: Action }) {
  return (
    <details>
      <summary className="text-accent">Input and output</summary>
      <pre className="mt-1 max-h-48 max-w-xl overflow-auto whitespace-pre-wrap break-all rounded-control bg-paper p-2 text-xs">
        {JSON.stringify({ input: action.input, output: action.output }, null, 2)}
      </pre>
    </details>
  );
}

export function ActionList({ actions }: { actions: Action[] }) {
  return (
    <ol>
      {actions.map((a) => (
        <li key={a.id} className="flex flex-wrap items-start gap-x-3 gap-y-1 border-b border-line px-5 py-2.5 last:border-0">
          <div className="min-w-0 flex-1 basis-60">
            <p className="font-medium">{humanize(a.tool_name)}</p>
            <ActionDetails action={a} />
          </div>
          <Badge tone={statusTone(a.status)}>{humanize(a.status)}</Badge>
          <UndoButton action={a} />
        </li>
      ))}
    </ol>
  );
}
