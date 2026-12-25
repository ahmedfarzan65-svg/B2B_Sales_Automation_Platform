import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useCan, useWorkspace, workspaceKey } from "@/auth/workspace";
import {
  Badge, Button, CheckboxField, DataTable, Dialog, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, SwitchField, TextareaField, TextField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { useTools } from "./ApprovalCard";
import { statusTone, TIER_HELP, TIERS, type Run, type Settings, type Tier } from "./types";

const useSettings = () => {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "strategist", "settings"],
    queryFn: ({ signal }) => api.get<Settings>(wsPath(ws.id, "strategist/settings"), undefined, signal),
  });
};

export default function Strategist() {
  const ws = useWorkspace();
  const settings = useSettings();
  return (
    <>
      <PageHeader title="AI strategist" description="Give it a goal. It reads your workspace data, suggests next steps and, if allowed, proposes changes."
        actions={settings.data && <SettingsDialog settings={settings.data} />} />
      <div className="flex flex-col gap-5">
        {settings.isPending ? <LoadingBlock rows={4} />
          : settings.isError ? <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />
          : <GoalForm key={settings.data.autonomy_tier} settings={settings.data} />}
        <Suggestions />
        <section>
          <h2 className="mb-2 text-lg">Recent runs</h2>
          <Runs key={ws.id} />
        </section>
      </div>
    </>
  );
}

function GoalForm({ settings }: { settings: Settings }) {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const allowed = TIERS.slice(0, TIERS.indexOf(settings.autonomy_tier) + 1);
  const [goal, setGoal] = useState("");
  const [tier, setTier] = useState<Tier>(settings.autonomy_tier);
  const [spend, setSpend] = useState("");
  const [data, setData] = useState("");
  const [problem, setProblem] = useState<string>();
  const run = useMutation({
    mutationFn: () => api.post<{ run_id: string }>(wsPath(ws.id, "strategist/runs"), {
      goal: goal.trim(), autonomy_tier: tier,
      ...(spend ? { spend_cap: spend } : {}), ...(data ? { data_cap: Number(data) } : {}),
    }),
    onSuccess: (r) => void navigate(workspaceHref(ws.id, `strategist/runs/${r.run_id}`)),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!goal.trim()) return setProblem("Describe what you want to achieve.");
    setProblem(undefined);
    run.mutate();
  };
  return (
    <Panel title="New goal">
      <form noValidate onSubmit={submit} className="flex max-w-3xl flex-col gap-4">
        <FormError message={run.isError ? errorMessage(run.error) : undefined} />
        <TextareaField label="Goal" rows={3} maxLength={1000} value={goal} error={problem} onChange={(e) => setGoal(e.target.value)}
          hint="For example: find stale deals and draft follow-up tasks." />
        <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <SelectField label="Autonomy for this run" value={tier} onChange={(e) => setTier(e.target.value as Tier)}
            options={allowed.map((t) => ({ value: t, label: TIER_HELP[t] }))} />
          <TextField label="Spend cap (USD)" type="number" min={0} step="0.01" value={spend} placeholder={String(settings.per_run_spend_cap)} onChange={(e) => setSpend(e.target.value)} />
          <TextField label="Record cap" type="number" min={0} max={1000} value={data} placeholder={String(settings.data_cap)} onChange={(e) => setData(e.target.value)} />
        </div>
        <p className="text-[13px] text-muted">Caps can only be lower than the workspace limits. The strategist cannot send email, delete data or move money.</p>
        <Button type="submit" variant="primary" className="self-start" permission="strategist.run" loading={run.isPending}>Start run</Button>
      </form>
    </Panel>
  );
}

function SettingsDialog({ settings }: { settings: Settings }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canEdit = useCan("strategist.configure");
  const tools = useTools();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(settings);
  const save = useMutation({
    mutationFn: () => api.patch(wsPath(ws.id, "strategist/settings"), form),
    onSuccess: () => {
      toast.success("Strategist limits saved");
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id, "strategist", "settings"] });
      void qc.invalidateQueries({ queryKey: workspaceKey(ws.id) });
    },
  });
  const num = (key: "per_run_spend_cap" | "monthly_spend_cap" | "data_cap", label: string, max: number) => (
    <TextField label={label} type="number" min={0} max={max} step={key === "data_cap" ? 1 : 0.01} value={form[key]}
      onChange={(e) => setForm((f) => ({ ...f, [key]: Number(e.target.value) }))} />
  );
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (v) { setForm(settings); save.reset(); } }} title="Autonomy and limits"
      description={canEdit ? "The ceiling for every run in this workspace." : "Only owners and admins can change these."}
      trigger={<Button permission="strategist.configure">Autonomy and limits</Button>}>
      <form noValidate onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="flex flex-col gap-4">
        <FormError message={save.isError ? errorMessage(save.error) : undefined} />
        <SelectField label="Highest autonomy tier" value={form.autonomy_tier} onChange={(e) => setForm((f) => ({ ...f, autonomy_tier: e.target.value as Tier }))}
          options={TIERS.map((t) => ({ value: t, label: TIER_HELP[t] }))} />
        <SwitchField label="Allow autonomous runs" hint="Without this, autonomous behaves as supervised." checked={form.autonomous_enabled}
          onCheckedChange={(v) => setForm((f) => ({ ...f, autonomous_enabled: v }))} />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 font-medium">Actions that may run without approval</legend>
          {tools.data?.filter((t) => t.writes).map((t) => (
            <CheckboxField key={t.name} label={humanize(t.name)} hint={t.description} checked={form.autonomous_actions.includes(t.name)}
              onCheckedChange={(v) => setForm((f) => ({ ...f, autonomous_actions: v === true ? [...f.autonomous_actions, t.name] : f.autonomous_actions.filter((n) => n !== t.name) }))} />
          ))}
        </fieldset>
        {num("per_run_spend_cap", "Spend cap per run (USD, at most 10)", 10)}
        {num("monthly_spend_cap", "Spend cap per month (USD, at most 500)", 500)}
        {num("data_cap", "Records read per run (at most 1000)", 1000)}
        <Button type="submit" variant="primary" loading={save.isPending}>Save limits</Button>
      </form>
    </Dialog>
  );
}

function Suggestions() {
  const ws = useWorkspace();
  const query = useQuery({
    queryKey: ["ws", ws.id, "strategist", "workflow-suggestions"],
    queryFn: ({ signal }) => api.get<{ action_type: string; suggestion: string }[]>(wsPath(ws.id, "strategist/workflow-suggestions"), undefined, signal),
  });
  if (!query.data?.length) return null;
  return (
    <Panel title="From your approvals">
      <ul className="list-disc pl-5">{query.data.map((s) => <li key={s.action_type}>{s.suggestion}</li>)}</ul>
    </Panel>
  );
}

function Runs() {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["status"] });
  const query = useQuery({
    queryKey: ["ws", ws.id, "strategist", "runs", table.params],
    queryFn: ({ signal }) => api.list<Run>(wsPath(ws.id, "strategist/runs"), table.params, signal),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.data.some((r) => r.status === "queued" || r.status === "running") ? 4000 : false),
  });
  const columns: ColumnDef<Run>[] = [
    { id: "goal", header: "Goal", enableHiding: false, cell: ({ row }) => <Link className="text-accent hover:underline" to={workspaceHref(ws.id, `strategist/runs/${row.original.id}`)}>{row.original.goal}</Link> },
    { id: "status", header: "Status", cell: ({ row }) => <Badge tone={statusTone(row.original.status)}>{humanize(row.original.status)}</Badge> },
    { id: "tier", header: "Tier", cell: ({ row }) => humanize(row.original.autonomy_tier) },
    { id: "trigger", header: "Started by", cell: ({ row }) => row.original.actor?.name ?? humanize(row.original.trigger) },
    { id: "spend", header: "Spend (USD)", meta: { align: "right" }, cell: ({ row }) => formatNumber(Number(row.original.spend)) },
    { id: "created", header: "Created", cell: ({ row }) => formatDateTime(row.original.created_at) },
  ];
  return (
    <DataTable label="Strategist runs" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(r) => r.id}
      loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
      filters={[{ key: "status", label: "Status", options: ["queued", "running", "completed", "failed", "cancelled"].map((v) => ({ value: v, label: humanize(v) })) }]}
      empty={{ title: "No runs yet", description: "Write a goal above and start your first run." }} />
  );
}
