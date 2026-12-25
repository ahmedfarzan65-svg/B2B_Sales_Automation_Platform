import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, CheckboxField, ConfirmDialog, Dialog, FormError, LoadingBlock, SelectField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatMoney, formatNumber } from "@/lib/format";
import { FIELD_LABELS, MODES, type Estimate } from "./model";

export type Scope = { lead_ids: string[] } | { lead_list_id: string };

/** Two steps: get a cost estimate, then confirm. Nothing is spent before the confirmation. */
export function RunDialog({ scope, open, onOpenChange }: { scope: Scope; open: boolean; onOpenChange: (v: boolean) => void }) {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const [fields, setFields] = useState<string[]>(["verified_email"]);
  const [mode, setMode] = useState("hit_rate_per_cost");
  const [maxSpend, setMaxSpend] = useState("");
  const [estimate, setEstimate] = useState<Estimate>();
  const providers = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "providers"],
    enabled: open,
    queryFn: ({ signal }) => api.get<{ fields: string[] }>(wsPath(ws.id, "enrichment/providers"), undefined, signal),
  });
  const ask = useMutation({
    mutationFn: () => api.post<Estimate>(wsPath(ws.id, "enrichment/estimate"), {
      ...scope, fields, provider_mode: mode, ...(maxSpend ? { max_spend: maxSpend } : {}),
    }),
    onSuccess: setEstimate,
  });
  const close = (v: boolean) => {
    if (!v) {
      setEstimate(undefined);
      ask.reset();
    }
    onOpenChange(v);
  };
  return (
    <>
      <Dialog open={open && !estimate} onOpenChange={close} title="Enrich leads" description="Choose what to look up. You see the cost before anything runs.">
        <form className="flex flex-col gap-4" onSubmit={(e) => {
          e.preventDefault();
          ask.mutate();
        }}>
          <FormError message={ask.error ? errorMessage(ask.error) : providers.error ? errorMessage(providers.error) : undefined} />
          <fieldset>
            <legend className="mb-2 font-medium">Fields to fill</legend>
            {providers.isPending ? <LoadingBlock rows={3} /> : (
              <div className="grid gap-2 sm:grid-cols-2">
                {providers.data?.fields.map((f) => (
                  <CheckboxField key={f} label={FIELD_LABELS[f] ?? f} checked={fields.includes(f)}
                    onCheckedChange={(on) => setFields(on === true ? [...fields, f] : fields.filter((x) => x !== f))} />
                ))}
              </div>
            )}
          </fieldset>
          <SelectField label="Provider order" options={MODES} value={mode} onChange={(e) => setMode(e.target.value)} />
          <TextField label="Spending limit in USD (optional)" type="number" min={0} step="0.01" value={maxSpend} onChange={(e) => setMaxSpend(e.target.value)} />
          <Button type="submit" variant="primary" loading={ask.isPending} disabled={!fields.length}>Estimate cost</Button>
        </form>
      </Dialog>
      {estimate && (
        <ConfirmDialog open onOpenChange={(v) => !v && close(false)} title="Start this enrichment run?" confirmLabel="Start run"
          consequence={<div className="space-y-2">
            <p>{estimate.note}</p>
            <p className="flex flex-wrap gap-2 text-[13px]">
              {estimate.providers.map((p) => (
                <span key={p.provider} className="inline-flex items-center gap-1">
                  {p.provider.replace(/-sandbox$/, "")} {formatMoney(p.unit_cost)}{p.sandbox && <Badge tone="warning">Sandbox</Badge>}
                </span>
              ))}
            </p>
          </div>}
          facts={[
            ["Leads", formatNumber(estimate.lead_count)],
            ["Leads with missing data", formatNumber(estimate.leads_needing_data)],
            ["Estimated cost", formatMoney(estimate.estimated_cost)],
            ["Highest possible cost", formatMoney(estimate.max_cost)],
            ["Answers already cached", formatNumber(estimate.cache_hits)],
            ["Budget left this month", formatMoney(estimate.budget.available)],
          ]}
          onConfirm={async () => {
            const run = await api.post<{ run_id: string }>(wsPath(ws.id, "enrichment/runs"),
              { estimate_id: estimate.estimate_id, confirm: true });
            toast.success("Enrichment started");
            close(false);
            await navigate(`/app/w/${ws.id}/enrichment/runs/${run.run_id}`);
          }} />
      )}
    </>
  );
}

export const RunButton = ({ onClick, label = "Enrich" }: { onClick: () => void; label?: string }) =>
  <Button size="sm" variant="primary" permission="enrichment.run" onClick={onClick}>{label}</Button>;
