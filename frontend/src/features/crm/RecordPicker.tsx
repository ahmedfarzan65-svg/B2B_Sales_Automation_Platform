import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Field, controlStyles } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";

export interface Picked { id: string; label: string }
interface Row { id: string; name?: string; first_name?: string; last_name?: string; email?: string; domain?: string | null }

const labelOf = (r: Row) =>
  r.name ?? (`${r.first_name ?? ""} ${r.last_name ?? ""}`.trim() || r.email || "Unnamed");

/** Server-side search and pick of companies or contacts. */
export function RecordPicker({ resource, label, value, onChange, multiple, error, hint }: {
  resource: "companies" | "contacts";
  label: string;
  value: Picked[];
  onChange: (next: Picked[]) => void;
  multiple?: boolean;
  error?: string;
  hint?: string;
}) {
  const ws = useWorkspace();
  const [text, setText] = useState("");
  const q = useDeferredValue(text.trim());
  const results = useQuery({
    queryKey: ["ws", ws.id, resource, "pick", q],
    queryFn: ({ signal }) => api.list<Row>(wsPath(ws.id, resource), { q, page_size: 8 }, signal).then((r) => r.data),
    enabled: q.length > 0,
  });
  const pick = (r: Row) => {
    const item = { id: r.id, label: labelOf(r) };
    onChange(multiple ? [...value.filter((v) => v.id !== r.id), item] : [item]);
    setText("");
  };
  return (
    <div className="flex flex-col gap-1.5">
      <Field label={label} error={error} hint={hint}>
        {(aria) => (
          <input {...aria} type="search" autoComplete="off" value={text} onChange={(e) => setText(e.target.value)}
            placeholder={`Search ${resource}`} className={cn(controlStyles, "h-9")} />
        )}
      </Field>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label={`Selected ${label.toLowerCase()}`}>
          {value.map((v) => (
            <li key={v.id} className="inline-flex items-center gap-1 rounded-control border border-line-strong bg-paper py-0.5 pl-2 pr-1">
              {v.label}
              <button type="button" aria-label={`Remove ${v.label}`} onClick={() => onChange(value.filter((x) => x.id !== v.id))}>
                <X className="size-3.5" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      {q && (
        <div className="max-h-44 overflow-y-auto rounded-control border border-line">
          {results.isPending ? <p className="px-3 py-2 text-muted">Searching…</p>
            : results.isError ? <p role="alert" className="px-3 py-2 text-danger">Search failed. Try again.</p>
            : results.data.length === 0 ? <p className="px-3 py-2 text-muted">No {resource} match. Add them in {resource === "companies" ? "Companies" : "Contacts"} first.</p>
            : (
              <ul>
                {results.data.map((r) => (
                  <li key={r.id}>
                    <button type="button" className="block w-full px-3 py-1.5 text-left hover:bg-accent-soft" onClick={() => pick(r)}>
                      {labelOf(r)}<span className="text-muted"> {r.email ?? r.domain ?? ""}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </div>
      )}
    </div>
  );
}
