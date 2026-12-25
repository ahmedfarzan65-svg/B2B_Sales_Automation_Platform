import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { controlStyles, Field } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";

export interface PickContact {
  id: string;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string;
  company: { name: string } | null;
}

export const contactName = (c: Pick<PickContact, "first_name" | "last_name" | "email">) =>
  `${c.first_name} ${c.last_name}`.trim() || c.email || "Unnamed contact";

/** Search box plus result list for choosing one contact. */
export function ContactPicker({ value, onChange, label = "Contact" }: {
  value: PickContact | null;
  onChange: (c: PickContact | null) => void;
  label?: string;
}) {
  const ws = useWorkspace();
  const [q, setQ] = useState("");
  const query = useQuery({
    queryKey: ["ws", ws.id, "contacts", "pick", q],
    queryFn: ({ signal }) => api.list<PickContact>(wsPath(ws.id, "contacts"), { q, page_size: 20 }, signal),
  });
  const rows = query.data?.data ?? [];
  const all = value && !rows.some((r) => r.id === value.id) ? [value, ...rows] : rows;
  return (
    <div className="flex flex-col gap-2">
      <Field label={label} error={query.error ? errorMessage(query.error) : undefined}
        hint={!query.isPending && all.length === 0 ? "No contacts found. Import leads first." : undefined}>
        {(aria) => (
          <div className="flex flex-col gap-2">
            <input type="search" className={cn(controlStyles, "h-9")} placeholder="Search by name or email" aria-label={`Search ${label.toLowerCase()}`}
              value={q} onChange={(e) => setQ(e.target.value)} />
            <select {...aria} className={cn(controlStyles, "h-9 pr-8")} value={value?.id ?? ""}
              onChange={(e) => onChange(all.find((c) => c.id === e.target.value) ?? null)}>
              <option value="">{query.isPending ? "Loading contacts…" : "Choose a contact"}</option>
              {all.map((c) => (
                <option key={c.id} value={c.id}>{contactName(c)}{c.company ? ` — ${c.company.name}` : ""}</option>
              ))}
            </select>
          </div>
        )}
      </Field>
    </div>
  );
}
