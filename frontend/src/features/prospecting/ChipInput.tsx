import { X } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Field } from "@/components/ui";
import { splitList } from "./utils";

/** A list of short values: type, press Enter or comma; each value can be removed. */
export function ChipInput({ label, value, onChange, hint, error, disabled, placeholder }: {
  label: ReactNode;
  value: string[];
  onChange: (next: string[]) => void;
  hint?: ReactNode;
  error?: string;
  disabled?: boolean;
  placeholder?: string;
}) {
  const [text, setText] = useState("");
  const commit = () => {
    const added = splitList(text);
    if (added.length) onChange([...new Set([...value, ...added])]);
    setText("");
  };
  return (
    <Field label={label} hint={hint} error={error}>
      {(aria) => (
        <div className="flex min-w-0 flex-wrap items-center gap-1.5 rounded-control border border-line-strong bg-surface px-2 py-1 focus-within:outline-2 focus-within:outline-accent">
          {value.map((v) => (
            <span key={v} className="inline-flex max-w-full items-center gap-1 rounded-control border border-line bg-paper pl-2 text-[13px]">
              <span className="truncate">{v}</span>
              {!disabled && (
                <button type="button" aria-label={`Remove ${v}`} className="p-1 text-muted hover:text-ink"
                  onClick={() => onChange(value.filter((x) => x !== v))}>
                  <X className="size-3" aria-hidden />
                </button>
              )}
            </span>
          ))}
          <input {...aria} disabled={disabled} value={text} placeholder={value.length ? "" : placeholder}
            className="h-7 min-w-28 flex-1 bg-transparent px-1 outline-none"
            onChange={(e) => (e.target.value.endsWith(",")
              ? (onChange([...new Set([...value, ...splitList(e.target.value)])]), setText(""))
              : setText(e.target.value))}
            onBlur={commit}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                commit();
              } else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
            }} />
        </div>
      )}
    </Field>
  );
}
