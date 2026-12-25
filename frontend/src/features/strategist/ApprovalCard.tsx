/** One proposed change: before and after, then approve, edit and approve, or reject (FR-AI-04, FR-AI-05). */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, Dialog, FormError, SelectField, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { statusTone, type Approval, type Tool } from "./types";

export const useTools = () => {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "strategist", "tools"],
    queryFn: ({ signal }) => api.get<Tool[]>(wsPath(ws.id, "strategist/tools"), undefined, signal),
    staleTime: 600_000,
  });
};

const show = (v: unknown) => (v === undefined || v === null || v === "" ? "–" : typeof v === "object" ? JSON.stringify(v) : String(v));

export function Diff({ before, after }: Approval["preview"]) {
  const keys = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-96 text-left">
        <caption className="sr-only">What changes</caption>
        <thead>
          <tr className="border-b border-line text-[13px] text-muted">
            <th scope="col" className="py-1.5 pr-3 font-medium">Field</th>
            <th scope="col" className="px-3 py-1.5 font-medium">Now</th>
            <th scope="col" className="px-3 py-1.5 font-medium">After approval</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const changed = show(before?.[k]) !== show(after?.[k]);
            return (
              <tr key={k} className="border-b border-line align-top last:border-0">
                <th scope="row" className="py-1.5 pr-3 font-medium">{humanize(k)}</th>
                <td className={`whitespace-pre-wrap break-words px-3 py-1.5 ${changed ? "bg-danger-soft" : ""}`}>{show(before?.[k])}</td>
                <td className={`whitespace-pre-wrap break-words px-3 py-1.5 ${changed ? "bg-success-soft font-medium" : ""}`}>{show(after?.[k])}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function ApprovalCard({ approval, showGoal = true }: { approval: Approval; showGoal?: boolean }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const tools = useTools();
  const tool = tools.data?.find((t) => t.name === approval.action_type);
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id] });
  const decide = async (decision: "approve" | "reject", body: Record<string, unknown>) => {
    const result = await api.post<Approval>(wsPath(ws.id, `approvals/${approval.id}/${decision}`), body);
    if (result.status === "executed") toast.success("Change applied");
    else if (result.status === "rejected") toast.success("Rejected");
    else toast.error(`Not applied (${result.status})`, result.comment);
    await refresh();
  };
  const title = tool?.description ?? humanize(approval.action_type);
  const pending = approval.status === "pending";

  return (
    <article className="min-w-0 rounded-panel border border-line bg-surface" aria-label={humanize(approval.action_type)}>
      <header className="flex flex-wrap items-start justify-between gap-2 border-b border-line px-5 py-3">
        <div className="min-w-0">
          <h2 className="text-[17px]">{humanize(approval.action_type)}</h2>
          <p className="text-[13px] text-muted">
            {showGoal && <>For: <Link className="text-accent hover:underline" to={workspaceHref(ws.id, `strategist/runs/${approval.run_id}`)}>{approval.goal}</Link>. </>}
            Proposed {formatDateTime(approval.created_at)}.
          </p>
        </div>
        <Badge tone={statusTone(approval.status)}>{humanize(approval.status)}</Badge>
      </header>
      <div className="flex flex-col gap-3 px-5 py-3">
        {approval.proposed_payload.reason && <p><span className="font-medium">Reason:</span> {approval.proposed_payload.reason}</p>}
        <Diff {...approval.preview} />
        {!pending && (approval.comment || approval.reviewed_by) && (
          <p className="text-[13px] text-muted">{approval.reviewed_by?.name ?? "System"}: {approval.comment || humanize(approval.status)}</p>
        )}
      </div>
      {pending && (
        <footer className="flex flex-wrap gap-2 border-t border-line px-5 py-3">
          <ConfirmDialog title="Apply this change?" confirmLabel="Approve and apply" consequence={<p>{title}. It runs now under your name.</p>}
            trigger={<Button variant="primary" permission="strategist.approve">Approve</Button>}
            onConfirm={() => decide("approve", { fingerprint: approval.fingerprint })} />
          {tool && <EditApproval approval={approval} tool={tool} onApprove={(args) => decide("approve", { fingerprint: approval.fingerprint, edited_payload: args })} />}
          <Reject onReject={(comment) => decide("reject", { comment })} />
        </footer>
      )}
    </article>
  );
}

function EditApproval({ approval, tool, onApprove }: {
  approval: Approval;
  tool: Tool;
  onApprove: (args: Record<string, string | number>) => Promise<unknown>;
}) {
  const initial = () => Object.fromEntries(Object.keys(tool.params).map((k) => [k, String(approval.proposed_payload.args[k] ?? "")]));
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState(initial);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    const args: Record<string, string | number> = {};
    for (const [name, spec] of Object.entries(tool.params)) {
      const v = values[name]!;
      if (v !== "") args[name] = spec.type === "int" ? Number(v) : v;
    }
    try {
      await onApprove(args);
      setOpen(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (v) { setValues(initial()); setError(undefined); } }}
      title="Edit before approving" description="Your version is checked again by the server before it runs."
      trigger={<Button permission="strategist.approve">Edit</Button>}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={error} />
        {Object.entries(tool.params).map(([name, spec]) => {
          const common = {
            key: name, label: `${humanize(name)}${spec.required ? "" : " (optional)"}`, value: values[name],
            onChange: (e: { target: { value: string } }) => setValues((s) => ({ ...s, [name]: e.target.value })),
          };
          const { key, ...props } = common;
          if (spec.choices) return <SelectField key={key} {...props} options={[{ value: "", label: "Not set" }, ...spec.choices.map((c) => ({ value: c, label: humanize(c) }))]} />;
          if (spec.type === "int") return <TextField key={key} {...props} type="number" min={spec.min} max={spec.max} />;
          if (spec.type === "uuid") return <TextField key={key} {...props} readOnly hint="Record reference; reject instead if it is the wrong record." />;
          return (spec.max ?? 500) > 200
            ? <TextareaField key={key} {...props} maxLength={spec.max} />
            : <TextField key={key} {...props} maxLength={spec.max} />;
        })}
        <Button type="submit" variant="primary" loading={busy}>Approve edited change</Button>
      </form>
    </Dialog>
  );
}

function Reject({ onReject }: { onReject: (comment: string) => Promise<unknown> }) {
  const [comment, setComment] = useState("");
  return (
    <ConfirmDialog title="Reject this change?" confirmLabel="Reject change" danger
      consequence={<TextareaField label="Why (optional)" maxLength={300} rows={2} value={comment} onChange={(e) => setComment(e.target.value)} />}
      trigger={<Button variant="ghost" permission="strategist.approve">Reject</Button>}
      onConfirm={() => onReject(comment)} />
  );
}
