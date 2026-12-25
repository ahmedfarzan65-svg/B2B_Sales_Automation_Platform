import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, controlStyles, ErrorState, LoadingBlock, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import { appendMention, MentionMenu, mentionedToast } from "../crm/Mentions";

interface Activity {
  id: string;
  summary: string;
  actor: { name: string } | null;
  occurred_at: string;
}

export function Timeline({ entity, id }: { entity: "contact" | "company"; id: string }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [body, setBody] = useState("");
  const key = ["ws", ws.id, "timeline", entity, id];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.list<Activity>(wsPath(ws.id, `timeline/${entity}/${id}`), { page_size: 100 }, signal),
  });
  const add = useMutation({
    mutationFn: () => api.post<{ mentioned?: string[] }>(wsPath(ws.id, "notes"), { entity_type: entity, entity_id: id, body }),
    onSuccess: (note) => {
      setBody("");
      toast.success("Note added", mentionedToast(note?.mentioned));
      return qc.invalidateQueries({ queryKey: key });
    },
    onError: (e) => toast.error("Note not saved", errorMessage(e)),
  });
  return (
    <div className="flex flex-col gap-4">
      <form className="flex flex-col items-start gap-2" onSubmit={(e) => {
        e.preventDefault();
        if (body.trim()) add.mutate();
      }}>
        <textarea aria-label="New note" rows={2} maxLength={10000} value={body} onChange={(e) => setBody(e.target.value)}
          placeholder="Write a note for the team. Use @ to notify someone." className={cn(controlStyles, "py-2")} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" size="sm" permission="crm.write" loading={add.isPending} disabled={!body.trim()}>Add note</Button>
          <MentionMenu onPick={(token) => setBody((b) => appendMention(b, token))} />
        </div>
      </form>
      {query.isPending ? <LoadingBlock rows={3} />
        : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
          : query.data.data.length === 0 ? <p className="text-muted">No activity yet. Notes, emails and changes appear here.</p>
            : (
              <ol className="border-l border-line">
                {query.data.data.map((a) => (
                  <li key={a.id} className="relative pb-4 pl-4 last:pb-0">
                    <span aria-hidden className="absolute -left-[3px] top-2 size-1.5 rounded-full bg-accent" />
                    <p className="whitespace-pre-wrap break-words">{a.summary}</p>
                    <p className="text-[13px] text-muted">{formatDateTime(a.occurred_at)}{a.actor && ` · ${a.actor.name}`}</p>
                  </li>
                ))}
              </ol>
            )}
    </div>
  );
}
