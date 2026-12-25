import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Button, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDateTime, humanize } from "@/lib/format";
import { REPLY_CLASSES, sender, type ReplyClass, type Thread, type ThreadDetail } from "./types";

const CONSEQUENCE: Record<ReplyClass, string> = {
  interested: "Marks the lead as replied and creates a follow-up task.",
  meeting_request: "Marks the lead as replied and creates a follow-up task.",
  question: "Marks the lead as replied.",
  not_interested: "Marks the lead as lost.",
  out_of_office: "Delays pending messages to this person by 5 days.",
  unsubscribe: "Suppresses the address permanently and stops every sequence.",
  bounce_or_other: "No automatic action.",
};

export default function Review() {
  const ws = useWorkspace();
  const queue = useQuery({
    queryKey: ["ws", ws.id, "inbox", "review"],
    queryFn: ({ signal }) => api.list<Thread>(wsPath(ws.id, "inbox/threads"), { needs_review: true, view: "all", page_size: 50 }, signal),
  });
  const current = queue.data?.data[0];
  return (
    <>
      <PageHeader title="Review queue" back={{ to: `/app/w/${ws.id}/inbox`, label: "Inbox" }}
        description={queue.data ? `${queue.data.meta.total} replies the classifier was not sure about.` : "Replies that need a human decision."} />
      {queue.isPending ? <LoadingBlock label="Loading queue" />
        : queue.error ? <ErrorState error={queue.error} onRetry={() => void queue.refetch()} />
          : !current ? (
            <Panel><EmptyState className="p-0" title="Nothing to review" description="Uncertain replies show up here."
              action={<Button asChild variant="primary"><Link to={`/app/w/${ws.id}/inbox`}>Go to the inbox</Link></Button>} /></Panel>
          ) : <ReviewItem key={current.id} thread={current} />}
    </>
  );
}

function ReviewItem({ thread }: { thread: Thread }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canReview = useCan("inbox.review");
  const [label, setLabel] = useState<ReplyClass>(thread.classification ?? "bounce_or_other");
  const detail = useQuery({
    queryKey: ["ws", ws.id, "inbox", "thread", thread.id],
    queryFn: ({ signal }) => api.get<ThreadDetail>(wsPath(ws.id, `inbox/threads/${thread.id}`), undefined, signal),
  });
  const submit = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, `threads/${thread.id}/classify-review`), { label }),
    onSuccess: () => toast.success(`Marked as ${humanize(label).toLowerCase()}`),
    onError: (e) => toast.error("Not saved", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "inbox"] }),
  });

  useEffect(() => {
    if (!canReview) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const picked = REPLY_CLASSES[Number(e.key) - 1];
      if (picked) setLabel(picked);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canReview]);

  const reply = detail.data?.messages.filter((m) => m.direction === "in").at(-1);
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <Panel title={thread.subject || "(no subject)"} description={`${sender(thread)} · ${formatDateTime(thread.last_message_at)}`}>
        {detail.isPending ? <LoadingBlock /> : detail.error ? <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
          : <p className="whitespace-pre-wrap break-words">{reply?.body_text ?? "No incoming message."}</p>}
        <p className="mt-4"><Link to={`/app/w/${ws.id}/inbox/${thread.id}`} className="text-accent underline">Open the conversation</Link></p>
      </Panel>
      <Panel title="What kind of reply is this?">
        <p className="mb-3 text-[13px] text-muted">
          Suggested: {thread.classification ? humanize(thread.classification) : "none"}
          {thread.confidence != null && ` at ${Math.round(thread.confidence * 100)}% confidence`}
        </p>
        {thread.confidence != null && (
          <div className="mb-4 h-1.5 rounded-full bg-line" aria-hidden><div className="h-1.5 rounded-full bg-warning" style={{ width: `${thread.confidence * 100}%` }} /></div>
        )}
        <fieldset disabled={!canReview} className="flex flex-col gap-1">
          <legend className="sr-only">Reply class. Press 1 to 7 to choose.</legend>
          {REPLY_CLASSES.map((c, i) => (
            <label key={c} className={cn("flex cursor-pointer items-center gap-3 rounded-control border px-3 py-2", label === c ? "border-accent bg-accent-soft" : "border-line")}>
              <input type="radio" name="label" className="accent-accent" checked={label === c} onChange={() => setLabel(c)} />
              <span className="flex-1">{humanize(c)}</span>
              <kbd className="text-xs text-muted">{i + 1}</kbd>
            </label>
          ))}
        </fieldset>
        <p className="mt-3 text-[13px]" role="status">{CONSEQUENCE[label]}</p>
        <Button className="mt-4" variant="primary" permission="inbox.review" loading={submit.isPending} onClick={() => submit.mutate()}>
          {label === thread.classification ? "Approve suggestion" : "Save correction"}
        </Button>
      </Panel>
    </div>
  );
}
