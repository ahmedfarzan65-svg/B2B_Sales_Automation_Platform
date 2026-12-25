import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Button, ConfirmDialog, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";

interface Side {
  id: string;
  name: string;
  domain?: string | null;
  email?: string | null;
  company?: string | null;
}
interface Pair {
  score: number;
  a: Side;
  b: Side;
}

/** Suggested duplicates for companies or contacts, with a choice of which record survives. */
export function Duplicates({ entity }: { entity: "companies" | "contacts" }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canMerge = useCan("leads.delete");
  const noun = entity === "companies" ? "company" : "contact";
  const query = useQuery({
    queryKey: ["ws", ws.id, entity, "duplicates"],
    queryFn: ({ signal }) => api.get<Pair[]>(wsPath(ws.id, `${entity}/duplicates`), undefined, signal),
  });
  return (
    <>
      <PageHeader title={`Duplicate ${entity}`} back={{ to: `/app/w/${ws.id}/${entity}`, label: entity === "companies" ? "Companies" : "Contacts" }}
        description="Records with near-identical names. Merging keeps one record, fills its blanks from the other and cannot be undone." />
      <Panel flush>
        {query.isPending ? <div className="p-5"><LoadingBlock /></div>
          : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
            : query.data.length === 0 ? (
              <EmptyState title="No likely duplicates" description="Nothing looks duplicated right now. Import more records or check again later."
                action={<Button asChild><Link to={`/app/w/${ws.id}/${entity}`}>Back to {entity}</Link></Button>} />
            ) : (
              <ul>
                {query.data.map((p) => (
                  <PairRow key={`${p.a.id}-${p.b.id}`} pair={p} noun={noun} canMerge={canMerge}
                    base={`/app/w/${ws.id}/${entity}`}
                    onMerge={async (primary, duplicate) => {
                      await api.post(wsPath(ws.id, `${entity}/merge`), { primary_id: primary, duplicate_ids: [duplicate] });
                      toast.success("Records merged");
                      await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
                    }} />
                ))}
              </ul>
            )}
      </Panel>
    </>
  );
}

function PairRow({ pair, noun, canMerge, base, onMerge }: {
  pair: Pair;
  noun: string;
  canMerge: boolean;
  base: string;
  onMerge: (primary: string, duplicate: string) => Promise<void>;
}) {
  const [keep, setKeep] = useState(pair.a.id);
  const drop = keep === pair.a.id ? pair.b : pair.a;
  const kept = keep === pair.a.id ? pair.a : pair.b;
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line px-5 py-3 last:border-0">
      <fieldset className="flex min-w-0 flex-1 basis-72 flex-col gap-1">
        <legend className="sr-only">Which {noun} to keep</legend>
        {[pair.a, pair.b].map((s) => (
          <label key={s.id} className="flex min-w-0 items-baseline gap-2">
            <input type="radio" name={`${pair.a.id}-${pair.b.id}`} checked={keep === s.id} onChange={() => setKeep(s.id)} />
            <Link to={`${base}/${s.id}`} className="font-medium text-accent hover:underline">{s.name || "Unnamed"}</Link>
            <span className="truncate text-[13px] text-muted">{[s.domain, s.email, s.company].filter(Boolean).join(" · ")}</span>
          </label>
        ))}
      </fieldset>
      <span className="tabular text-[13px] text-muted">{Math.round(pair.score * 100)}% similar</span>
      <ConfirmDialog danger title={`Merge these two ${noun} records?`} confirmLabel="Merge records"
        consequence={<p>{drop.name} is merged into {kept.name} and then removed. This cannot be undone.</p>}
        trigger={<Button size="sm" permission="leads.delete" disabled={!canMerge}>Merge</Button>}
        onConfirm={() => onMerge(keep, drop.id)} />
    </li>
  );
}
