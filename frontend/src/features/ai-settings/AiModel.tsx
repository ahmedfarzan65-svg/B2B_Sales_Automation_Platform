import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { Link } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, DataTable, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, TextField, toast,
  useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";

interface Config {
  provider: string;
  model: string;
  token_cap_per_run: number;
  providers: { provider: string; default_model: string; key_stored: boolean }[];
}
interface Trace {
  id: string;
  purpose: string;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost: number;
  latency_ms: number;
  status: string;
  error: string;
  created_at: string;
}

const NAMES: Record<string, string> = { local: "Built-in rules (no key)", anthropic: "Anthropic", openai: "OpenAI" };

export default function AiModel() {
  const ws = useWorkspace();
  const key = ["ws", ws.id, "ai-config"];
  const config = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<Config>(wsPath(ws.id, "ai/config"), undefined, signal),
  });
  return (
    <>
      <PageHeader title="AI model" description="Which model drafts profiles and messages, and a record of every request." />
      <div className="mb-8 max-w-2xl">
        {config.isPending ? <LoadingBlock />
          : config.error ? <ErrorState error={config.error} onRetry={() => void config.refetch()} />
            : <ConfigForm key={JSON.stringify(config.data)} config={config.data} />}
      </div>
      <Traces />
    </>
  );
}

function ConfigForm({ config }: { config: Config }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canManage = useCan("providers.manage");
  const [provider, setProvider] = useState(config.provider);
  const [model, setModel] = useState(config.model);
  const [cap, setCap] = useState(String(config.token_cap_per_run));
  const capError = /^\d+$/.test(cap) && +cap >= 1000 && +cap <= 1_000_000 ? undefined : "Between 1,000 and 1,000,000.";
  const modelError = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/.test(model) ? undefined : "Enter a valid model name.";
  const save = useMutation({
    mutationFn: () => api.patch(wsPath(ws.id, "ai/config"), { provider, model, token_cap_per_run: Number(cap) }),
    onSuccess: () => {
      toast.success("AI settings saved");
      return qc.invalidateQueries({ queryKey: ["ws", ws.id, "ai-config"] });
    },
  });
  const test = useMutation({
    mutationFn: () => api.post<{ detail?: string; model?: string }>(wsPath(ws.id, "ai/test")),
    onSuccess: (r) => toast.success("Connection works", r.detail ?? r.model),
    onError: (e) => toast.error("Connection failed", errorMessage(e)),
    onSettled: () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "ai-traces"] }),
  });
  const chosen = config.providers.find((p) => p.provider === provider);
  return (
    <Panel title="Model">
      <form className="flex flex-col gap-4" onSubmit={(e) => {
        e.preventDefault();
        if (!capError && !modelError) save.mutate();
      }}>
        <FormError message={save.error ? errorMessage(save.error) : undefined} />
        <SelectField label="Provider" value={provider} disabled={!canManage}
          onChange={(e) => {
            setProvider(e.target.value);
            setModel(config.providers.find((p) => p.provider === e.target.value)?.default_model ?? model);
          }}
          options={config.providers.map((p) => ({ value: p.provider, label: NAMES[p.provider] ?? p.provider }))} />
        {chosen && !chosen.key_stored && (
          <p className="text-warning">No key is saved for this provider, so the built-in rules are used.{" "}
            <Link className="text-accent underline" to={`/app/w/${ws.id}/settings/providers`}>Add a key</Link></p>
        )}
        <TextField label="Model" value={model} disabled={!canManage} error={modelError} onChange={(e) => setModel(e.target.value)} />
        <TextField label="Token limit per run" inputMode="numeric" value={cap} disabled={!canManage} error={capError} onChange={(e) => setCap(e.target.value)} />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" permission="providers.manage" loading={save.isPending}>Save settings</Button>
          <Button permission="providers.manage" loading={test.isPending} onClick={() => test.mutate()}>Test saved connection</Button>
        </div>
      </form>
    </Panel>
  );
}

function Traces() {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["purpose"] });
  const query = useQuery({
    queryKey: ["ws", ws.id, "ai-traces", table.params],
    queryFn: ({ signal }) => api.list<Trace>(wsPath(ws.id, "ai/traces"), table.params, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<Trace>[] = [
    { id: "time", header: "Time", cell: ({ row }) => formatDateTime(row.original.created_at) },
    { id: "purpose", header: "Purpose", cell: ({ row }) => humanize(row.original.purpose) },
    { id: "model", header: "Model", cell: ({ row }) => `${row.original.provider} · ${row.original.model}` },
    { id: "status", header: "Result", cell: ({ row: { original: t } }) =>
      <span title={t.error}><Badge tone={t.status === "ok" ? "success" : "warning"}>{humanize(t.status)}</Badge></span> },
    { id: "tokens", header: "Tokens", meta: { align: "right" }, cell: ({ row }) => formatNumber(row.original.input_tokens + row.original.output_tokens) },
    { id: "cost", header: "Cost (USD)", meta: { align: "right" }, cell: ({ row }) => row.original.cost.toFixed(4) },
    { id: "latency", header: "Time taken", meta: { align: "right" }, cell: ({ row }) => `${formatNumber(row.original.latency_ms)} ms` },
  ];
  return (
    <section>
      <h2 className="mb-3 text-lg">Request log</h2>
      <DataTable label="AI requests" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(t) => t.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        filters={[
          { key: "purpose", label: "Purpose", options: [{ value: "icp", label: "ICP" }, { value: "column", label: "Column" }, { value: "test", label: "Test" }] },
        ]}
        empty={{ title: "No requests yet", description: "Draft an ICP or run an AI column and it appears here.",
          action: <Button asChild><Link to={`/app/w/${ws.id}/icps/new`}>Draft an ICP</Link></Button> }} />
    </section>
  );
}
