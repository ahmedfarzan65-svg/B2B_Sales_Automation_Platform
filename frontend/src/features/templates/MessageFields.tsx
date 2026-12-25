import { useRef } from "react";

import { TextareaField, TextField } from "@/components/ui";
import { MergeInsert } from "./MergeInsert";
import { insertAt, unknownFields } from "./mergeFields";

/** Subject and body with merge-field insertion at the caret of whichever field was last focused. */
export function MessageFields({ subject, body, onChange, disabled, subjectHint, rows = 10 }: {
  subject: string;
  body: string;
  onChange: (patch: { subject?: string; body?: string }) => void;
  disabled?: boolean;
  subjectHint?: string;
  rows?: number;
}) {
  const subjectRef = useRef<HTMLInputElement | null>(null);
  const bodyRef = useRef<HTMLTextAreaElement | null>(null);
  const last = useRef<"subject" | "body">("body");
  const wrapper = useRef<HTMLDivElement>(null);
  const unknown = unknownFields(subject, body);

  function insert(token: string) {
    const which = last.current;
    const el = which === "subject" ? subjectRef.current : bodyRef.current;
    const value = which === "subject" ? subject : body;
    const next = insertAt(value, el?.selectionStart ?? value.length, el?.selectionEnd ?? value.length, token);
    onChange({ [which]: next.value });
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(next.caret, next.caret);
    });
  }

  return (
    <div ref={wrapper} className="flex flex-col gap-3">
      <TextField label="Subject" hint={subjectHint} value={subject} disabled={disabled} maxLength={300}
        ref={subjectRef} onFocus={() => (last.current = "subject")} onChange={(e) => onChange({ subject: e.target.value })} />
      <TextareaField label="Message" rows={rows} value={body} disabled={disabled} maxLength={10000}
        ref={bodyRef} onFocus={() => (last.current = "body")} onChange={(e) => onChange({ body: e.target.value })}
        error={unknown.length ? `Unknown merge fields: ${unknown.join(", ")}` : undefined}
        hint="Add a fallback like {{first_name|there}}. An unfilled field blocks the send." />
      <div><MergeInsert onInsert={insert} disabled={disabled} /></div>
    </div>
  );
}
