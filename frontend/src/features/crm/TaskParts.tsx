import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, Dialog, FormError, SelectField, TextareaField, TextField, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { useMembers } from "./queries";
import type { Task } from "./types";

export const KIND_LABEL: Record<Task["kind"], string> = { todo: "To do", call: "Call", linkedin: "LinkedIn" };

/** ISO time to the value a datetime-local input expects. */
export const toLocalInput = (iso: string | null | undefined) => {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export function DueText({ task }: { task: Task }) {
  const late = task.status === "open" && task.due_at && new Date(task.due_at) < new Date();
  return (
    <span className={late ? "text-danger" : undefined}>
      {task.due_at ? formatDateTime(task.due_at) : "No due date"}{late && " (overdue)"}
    </span>
  );
}

export function TaskDialog({ task, dealId, trigger }: { task?: Task; dealId?: string; trigger: ReactElement }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const members = useMembers();
  const [open, setOpen] = useState(false);
  const initial = () => ({
    title: task?.title ?? "", kind: task?.kind ?? "todo", due_at: toLocalInput(task?.due_at),
    assignee_id: task?.assignee?.id ?? "", notes: task?.notes ?? "",
  });
  const [form, setForm] = useState(initial);
  const [problem, setProblem] = useState<{ title?: string; due_at?: string }>({});
  const save = useMutation({
    mutationFn: () => {
      const { kind, assignee_id, ...rest } = form;
      const body = { ...rest, title: form.title.trim(), due_at: new Date(form.due_at).toISOString(), ...(assignee_id ? { assignee_id } : {}) };
      return task
        ? api.patch(wsPath(ws.id, `tasks/${task.id}`), body)
        : api.post(wsPath(ws.id, "tasks"), { ...body, kind, ...(dealId ? { deal_id: dealId } : {}) });
    },
    onSuccess: () => {
      toast.success(task ? "Task saved" : "Task added");
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const next = { title: form.title.trim() ? undefined : "Say what needs doing.", due_at: form.due_at ? undefined : "Choose when it is due." };
    setProblem(next);
    if (!next.title && !next.due_at) save.mutate();
  };
  const field = (key: keyof ReturnType<typeof initial>) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });
  return (
    <Dialog open={open} trigger={trigger} title={task ? "Edit task" : "New task"}
      onOpenChange={(v) => { setOpen(v); if (v) { setForm(initial()); setProblem({}); save.reset(); } }}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={save.isError ? errorMessage(save.error) : undefined} />
        <TextField label="Task" maxLength={200} error={problem.title} {...field("title")} />
        {!task && <SelectField label="Type" options={Object.entries(KIND_LABEL).map(([value, label]) => ({ value, label }))} {...field("kind")} />}
        <TextField label="Due" type="datetime-local" error={problem.due_at} {...field("due_at")} />
        <SelectField label="Assignee" options={[{ value: "", label: task ? "Unchanged" : "Me" }, ...(members.data ?? []).map((m) => ({ value: m.user_id, label: m.name || m.email }))]} {...field("assignee_id")} />
        <TextareaField label="Notes" maxLength={4000} {...field("notes")} />
        <Button type="submit" variant="primary" loading={save.isPending}>{task ? "Save task" : "Add task"}</Button>
      </form>
    </Dialog>
  );
}

export function CompleteTask({ task }: { task: Task }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const done = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, `tasks/${task.id}/complete`), { note }),
    onSuccess: () => {
      toast.success("Task completed");
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
  });
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); setNote(""); done.reset(); }} title="Complete task" description={task.title}
      trigger={<Button size="sm" permission="crm.write" aria-label={`Complete ${task.title}`}>Complete</Button>}>
      <form onSubmit={(e) => { e.preventDefault(); done.mutate(); }} className="flex flex-col gap-4">
        <FormError message={done.isError ? errorMessage(done.error) : undefined} />
        <TextareaField label="What happened (optional)" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
        <Button type="submit" variant="primary" loading={done.isPending}>Mark done</Button>
      </form>
    </Dialog>
  );
}

export function TaskRow({ task }: { task: Task }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-2.5 last:border-0">
      <div className="min-w-0">
        <p className="break-words font-medium">{task.title}</p>
        <p className="text-[13px] text-muted">{KIND_LABEL[task.kind]}, <DueText task={task} /></p>
      </div>
      {task.status === "open" ? <CompleteTask task={task} /> : <Badge tone={task.status === "done" ? "success" : "neutral"}>{humanize(task.status)}</Badge>}
    </li>
  );
}
