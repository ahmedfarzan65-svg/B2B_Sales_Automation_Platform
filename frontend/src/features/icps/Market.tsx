import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Button, EmptyState, ErrorState, FigureStrip, FormError, LoadingBlock, Panel, StatFigure, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { ChipInput } from "../prospecting/ChipInput";
import type { IcpDetailData, Persona } from "./model";

interface Counts { contacts: number; verified_email: number; already_leads: number }
export interface Preview {
  note: string;
  version_no: number;
  companies_in_workspace: number;
  companies_checked: number;
  matching_companies: number;
  all_contacts: Counts;
  target_contacts: Counts | null;
  personas: (Counts & { name: string })[];
}

export function Market({ icp, onSaved }: { icp: IcpDetailData; onSaved: () => unknown }) {
  return (
    <div className="flex flex-col gap-4">
      <MarketPreview icp={icp} />
      <Personas icp={icp} onSaved={onSaved} />
    </div>
  );
}

export function MarketPreview({ icp }: { icp: IcpDetailData }) {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "icps", icp.id, "market", icp.current_version, JSON.stringify(icp.personas)],
    enabled: icp.current_version > 0,
    queryFn: ({ signal }) => api.get<Preview>(wsPath(ws.id, `icps/${icp.id}/market-preview`), undefined, signal),
    retry: false,
  });
  if (!icp.current_version) {
    return <Panel flush><EmptyState title="Save a version first" description="The preview counts companies that match saved criteria."
      action={<Button asChild><Link to="?tab=profile">Go to profile</Link></Button>} /></Panel>;
  }
  if (query.isPending) return <LoadingBlock rows={3} />;
  if (query.error) return <Panel title="Market preview"><ErrorState error={query.error} onRetry={() => void query.refetch()} /></Panel>;
  const p = query.data;
  const rows: (Counts & { name: string })[] = [
    { name: "All contacts at matching companies", ...p.all_contacts },
    ...(p.target_contacts ? [{ name: "Matching the profile's buyer titles", ...p.target_contacts }] : []),
    ...p.personas,
  ];
  return (
    <Panel title="Market preview, from your workspace data" description={p.note}>
      <FigureStrip>
        <StatFigure label="Matching companies" value={p.matching_companies} note={`of ${p.companies_checked} checked`} />
        <StatFigure label="Contacts there" value={p.all_contacts.contacts} />
        <StatFigure label="Verified emails" value={p.all_contacts.verified_email} />
        <StatFigure label="Already leads" value={p.all_contacts.already_leads} />
      </FigureStrip>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-md text-left">
          <caption className="sr-only">Contacts at matching companies</caption>
          <thead><tr className="border-b border-line text-[13px] text-muted">
            {["Who", "Contacts", "Verified email", "Already leads"].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>)}
          </tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.name} className="border-b border-line last:border-0">
              <th scope="row" className="py-2 pr-4 font-medium">{r.name}</th>
              <td className="tabular pr-4">{r.contacts}</td><td className="tabular pr-4">{r.verified_email}</td><td className="tabular">{r.already_leads}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </Panel>
  );
}

const blank = (): Persona => ({ name: "", job_titles: [], seniorities: [], notes: "" });

function Personas({ icp, onSaved }: { icp: IcpDetailData; onSaved: () => unknown }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canWrite = useCan("icp.write");
  const [items, setItems] = useState<Persona[]>(icp.personas ?? []);
  const change = (i: number, patch: Partial<Persona>) => setItems((list) => list.map((p, j) => (j === i ? { ...p, ...patch } : p)));
  const save = useMutation({
    mutationFn: () => api.put(wsPath(ws.id, `icps/${icp.id}/personas`), { personas: items }),
    onSuccess: async () => {
      toast.success("Personas saved");
      await onSaved();
      await qc.invalidateQueries({ queryKey: ["ws", ws.id, "icps", icp.id, "market"] });
    },
  });
  return (
    <Panel title="Personas" description="Up to five kinds of people you want to reach inside a matching company." actions={
      <Button permission="icp.write" onClick={() => setItems((list) => [...list, blank()])}
        disabledReason={items.length >= 5 ? "Five personas is the most." : undefined}>Add persona</Button>}>
      <form className="flex max-w-xl flex-col gap-5" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {items.length === 0 && <p className="text-muted">No personas yet. Add one, such as the person who signs off the purchase.</p>}
        {items.map((p, i) => (
          <fieldset key={i} disabled={!canWrite} className="flex min-w-0 flex-col gap-3 border-b border-line pb-4">
            <TextField label="Persona name" maxLength={80} value={p.name} onChange={(e) => change(i, { name: e.target.value })} />
            <ChipInput label="Job titles" value={p.job_titles} onChange={(v) => change(i, { job_titles: v })} disabled={!canWrite} />
            <ChipInput label="Seniority" value={p.seniorities} onChange={(v) => change(i, { seniorities: v })} disabled={!canWrite} />
            <TextareaField label="Notes (optional)" rows={2} maxLength={500} value={p.notes} onChange={(e) => change(i, { notes: e.target.value })} />
            <div><Button size="sm" variant="ghost" permission="icp.write" onClick={() => setItems((list) => list.filter((_, j) => j !== i))}>Remove persona</Button></div>
          </fieldset>
        ))}
        <FormError message={save.error ? errorMessage(save.error) : undefined} />
        <div><Button type="submit" variant="primary" permission="icp.write" loading={save.isPending}>Save personas</Button></div>
      </form>
    </Panel>
  );
}
