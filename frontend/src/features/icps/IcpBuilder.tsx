import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, controlStyles, ErrorState, FormError, LoadingBlock, PageHeader, Panel, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { applyApiError } from "@/lib/forms";
import type { Company } from "../prospecting/types";
import { IcpEditor } from "./IcpEditor";
import { JobStatus } from "./JobStatus";
import { toAttributes, type Draft } from "./model";
import { useJob } from "./useJob";

const schema = z.object({
  name: z.string().trim().min(1, "Name this profile.").max(140),
  website_url: z.string().trim().max(200),
  description: z.string().max(10000),
  target_goal: z.string().max(500),
});
type Values = z.infer<typeof schema>;

export default function IcpBuilder() {
  const ws = useWorkspace();
  const [params, setParams] = useSearchParams();
  const jobId = params.get("job");
  return (
    <>
      <PageHeader title="New ideal customer profile" back={{ to: `/app/w/${ws.id}/icps`, label: "ICPs" }}
        description="Give a website, a description or example customers. You review and edit the draft before anything is saved." />
      {jobId ? <Review jobId={jobId} onRestart={() => setParams({})} /> : <Inputs onStarted={(id) => setParams({ job: id })} />}
    </>
  );
}

function Inputs({ onStarted }: { onStarted: (jobId: string) => void }) {
  const ws = useWorkspace();
  const [seeds, setSeeds] = useState<{ id: string; name: string }[]>([]);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", website_url: ws.company_website ?? "", description: "", target_goal: "" },
  });
  const generate = useMutation({
    mutationFn: (v: Values) => api.post<{ job_id: string }>(wsPath(ws.id, "icps/generate"),
      { ...v, seed_company_ids: seeds.map((s) => s.id) }),
    onSuccess: (r) => onStarted(r.job_id),
    onError: (e) => applyApiError(form, e),
  });
  const { errors } = form.formState;
  return (
    <form noValidate className="max-w-2xl" onSubmit={form.handleSubmit((v) => {
      if (!v.website_url && !v.description.trim() && !seeds.length) {
        form.setError("website_url", { message: "Give a website, a description or at least one seed company." });
        return;
      }
      generate.mutate(v);
    })}>
      <Panel title="Sources">
        <div className="flex flex-col gap-4">
          <FormError message={errors.root?.message} />
          <TextField label="Profile name" error={errors.name?.message} {...form.register("name")} />
          <TextField label="Your website" hint="Public pages only." placeholder="https://example.com" error={errors.website_url?.message} {...form.register("website_url")} />
          <TextareaField label="What you sell and to whom" rows={5} error={errors.description?.message} {...form.register("description")} />
          <TextField label="Goal (optional)" placeholder="Book demos with sales leaders" error={errors.target_goal?.message} {...form.register("target_goal")} />
          <SeedPicker value={seeds} onChange={setSeeds} />
          <div><Button type="submit" variant="primary" permission="icp.write" loading={generate.isPending}>Draft the profile</Button></div>
        </div>
      </Panel>
    </form>
  );
}

export function SeedPicker({ value, onChange }: {
  value: { id: string; name: string }[];
  onChange: (next: { id: string; name: string }[]) => void;
}) {
  const ws = useWorkspace();
  const [q, setQ] = useState("");
  const found = useQuery({
    queryKey: ["ws", ws.id, "companies", "seed-search", q],
    enabled: q.trim().length > 1,
    queryFn: ({ signal }) => api.list<Company>(wsPath(ws.id, "companies"), { q: q.trim(), page_size: 6 }, signal),
  });
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="seed-search" className="font-medium">Example customers (seed companies)</label>
      <input id="seed-search" type="search" value={q} onChange={(e) => setQ(e.target.value)}
        placeholder="Search your companies" className={cn(controlStyles, "h-9")} />
      {q.trim().length > 1 && found.data && (
        found.data.data.length === 0 ? <p className="text-[13px] text-muted">No company matches. Import or add companies first.</p> : (
          <ul className="rounded-control border border-line">
            {found.data.data.map((c) => (
              <li key={c.id} className="border-b border-line last:border-0">
                <button type="button" className="flex w-full justify-between gap-3 px-3 py-2 text-left hover:bg-paper"
                  onClick={() => {
                    if (!value.some((s) => s.id === c.id)) onChange([...value, { id: c.id, name: c.name }]);
                    setQ("");
                  }}>
                  <span>{c.name}</span><span className="truncate text-muted">{c.domain}</span>
                </button>
              </li>
            ))}
          </ul>
        )
      )}
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.map((s) => (
            <li key={s.id}>
              <Button size="sm" onClick={() => onChange(value.filter((x) => x.id !== s.id))} aria-label={`Remove ${s.name}`}>
                {s.name}<X />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Review({ jobId, onRestart }: { jobId: string; onRestart: () => void }) {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const job = useJob(jobId);
  if (job.isPending) return <LoadingBlock />;
  if (job.error) return <ErrorState error={job.error} onRetry={() => void job.refetch()} />;
  const { status, result, icp_id, error, created_at } = job.data;
  if (status === "failed") {
    return (
      <Panel className="max-w-2xl">
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="font-medium text-danger">{error || "The profile could not be drafted."}</p>
          <Button onClick={onRestart}>Change the sources and try again</Button>
        </div>
      </Panel>
    );
  }
  if (status !== "done" || !result) return <Panel className="max-w-2xl"><JobStatus status={status} since={created_at} /></Panel>;
  return (
    <div className="flex max-w-3xl flex-col gap-4">
      {result.warnings.length > 0 && (
        <ul role="alert" className="rounded-panel border border-warning/40 bg-warning-soft px-5 py-3 text-warning">
          {result.warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>
      )}
      <p className="text-[13px] text-muted">Drafted by {result.model.startsWith("local") ? "the built-in rules engine" : result.model}. Nothing is saved until you save version 1.</p>
      <IcpEditor attributes={result.attributes} rationale={result.rationale} weights={result.weights} submitLabel="Save version"
        onSave={async (d: Draft) => {
          await api.post(wsPath(ws.id, `icps/${icp_id}/versions`), { attributes: toAttributes(d), weights: d.weights, job_id: jobId });
          toast.success("ICP version saved");
          await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
          await navigate(`/app/w/${ws.id}/icps/${icp_id}`);
        }} />
    </div>
  );
}
