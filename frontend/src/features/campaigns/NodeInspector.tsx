import { useQuery } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { Button, SelectField, TextareaField, TextField } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { MessageFields } from "../templates/MessageFields";
import { MergeInsert } from "../templates/MergeInsert";
import type { Template } from "../templates/mergeFields";
import { NODE_LABEL } from "./graph";
import type { SeqNode } from "./types";

interface Variant { key: string; subject?: string; body?: string; template_id?: string }

/** Settings for the selected step. Changes apply to the local draft until the sequence is saved. */
export function NodeInspector({ node, onChange, readOnly }: {
  node: SeqNode;
  onChange: (data: Record<string, unknown>) => void;
  readOnly: boolean;
}) {
  const ws = useWorkspace();
  const d = node.data;
  const str = (k: string) => (typeof d[k] === "string" ? (d[k]) : "");
  const set = (patch: Record<string, unknown>) => onChange({ ...d, ...patch });
  const templates = useQuery({
    queryKey: ["ws", ws.id, "templates", "options"],
    queryFn: ({ signal }) => api.list<Template>(wsPath(ws.id, "templates"), { page_size: 200 }, signal),
    enabled: node.type === "email",
  });
  const variant = (Array.isArray(d.variants) ? (d.variants as Variant[])[0] : undefined);

  switch (node.type) {
    case "email":
      return (
        <div className="flex flex-col gap-4">
          <SelectField label="Message source" value={str("template_id")} disabled={readOnly}
            hint={templates.error ? "Templates could not be loaded." : "A saved template is read at send time."}
            onChange={(e) => {
              const id = e.target.value;
              if (id) set({ template_id: id, subject: "", body: "" });
              else onChange(Object.fromEntries(Object.entries(d).filter(([k]) => k !== "template_id")));
            }}
            options={[{ value: "", label: "Write it here" }, ...(templates.data?.data ?? []).map((t) => ({ value: t.id, label: t.name }))]} />
          {!str("template_id") && (
            <MessageFields subject={str("subject")} body={str("body")} disabled={readOnly} rows={8}
              subjectHint="Leave empty on follow-ups to reply in the same thread." onChange={(p) => set(p)} />
          )}
          {variant ? (
            <fieldset className="flex flex-col gap-3 border-t border-line pt-4">
              <legend className="font-medium">Variant B</legend>
              <p className="text-[13px] text-muted">Half of the recipients get variant B. Results appear per variant.</p>
              <MessageFields subject={variant.subject ?? ""} body={variant.body ?? ""} disabled={readOnly} rows={6}
                onChange={(p) => set({ variants: [{ ...variant, ...p }] })} />
              {!readOnly && <div><Button size="sm" onClick={() => set({ variants: [] })}>Remove variant B</Button></div>}
            </fieldset>
          ) : !readOnly && (
            <div><Button size="sm" onClick={() => set({ variants: [{ key: "B", subject: str("subject"), body: str("body") }] })}>Add variant B</Button></div>
          )}
        </div>
      );
    case "wait":
      return (
        <TextField label="Days to wait" type="number" min={1} max={90} disabled={readOnly} hint="Between 1 and 90 days."
          value={String(d.days ?? "")} onChange={(e) => set({ days: e.target.value === "" ? "" : Number(e.target.value) })} />
      );
    case "condition":
      return (
        <SelectField label="Check" value={str("on")} disabled={readOnly} onChange={(e) => set({ on: e.target.value })}
          hint="Open and click checks need tracking switched on for the campaign. Opens are only directional."
          options={[{ value: "reply", label: "Did they reply?" }, { value: "open", label: "Did they open it?" },
            { value: "click", label: "Did they click a link?" }, { value: "bounce", label: "Did it bounce?" }]} />
      );
    case "sms":
      return (
        <div className="flex flex-col gap-3">
          <TextareaField label="SMS message" rows={5} maxLength={1400} disabled={readOnly} value={str("body")}
            hint={`${str("body").length} characters. Only sent to contacts with recorded SMS consent; an opt-out line is added.`}
            onChange={(e) => set({ body: e.target.value })} />
          <div><MergeInsert disabled={readOnly} onInsert={(t) => set({ body: str("body") + t })} /></div>
        </div>
      );
    case "linkedin_task":
    case "call_task":
      return (
        <div className="flex flex-col gap-4">
          <p className="text-muted">This creates a task for a person. Nothing is automated on {node.type === "call_task" ? "the phone" : "LinkedIn"}.</p>
          <TextField label="Task title" maxLength={200} disabled={readOnly} value={str("title")} onChange={(e) => set({ title: e.target.value })} />
          <TextareaField label="Notes for the assignee" rows={4} maxLength={2000} disabled={readOnly} value={str("notes")} onChange={(e) => set({ notes: e.target.value })} />
        </div>
      );
    default:
      return <p className="text-muted">{NODE_LABEL[node.type]} has no settings. Add steps with the controls above.</p>;
  }
}
