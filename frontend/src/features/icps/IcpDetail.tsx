import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, DataTable, EmptyState, ErrorState, LoadingBlock, PageHeader, Panel, SelectField,
  Tabs, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { Score } from "../prospecting/bits";
import type { Company } from "../prospecting/types";
import { safeUrl } from "../prospecting/utils";
import { SeedPicker } from "./IcpBuilder";
import { IcpEditor, RationaleNote } from "./IcpEditor";
import { JobStatus } from "./JobStatus";
import { Market } from "./Market";
import {
  ATTRIBUTE_LABELS, DEFAULT_WEIGHTS, toAttributes, type Draft, type IcpDetailData, type Version,
} from "./model";
import { useJob } from "./useJob";

export default function IcpDetail() {
  const ws = useWorkspace();
  const { icpId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [search, setSearch] = useSearchParams();
  const key = ["ws", ws.id, "icps", icpId];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<IcpDetailData>(wsPath(ws.id, `icps/${icpId}`), undefined, signal),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "icps"] });
  const status = useMutation({
    mutationFn: (s: string) => api.patch(wsPath(ws.id, `icps/${icpId}`), { status: s }),
    onSuccess: () => toast.success("Status changed"),
    onError: (e) => toast.error("Status not changed", errorMessage(e)),
    onSettled: refresh,
  });
  if (query.isPending) return <LoadingBlock rows={8} />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const icp = query.data;
  const tab = search.get("tab") ?? "profile";
  const pending = icp.latest_job && ["queued", "running"].includes(icp.latest_job.status);
  const next = icp.status === "active" ? "archived" : "active";
  return (
    <>
      <PageHeader title={icp.name} back={{ to: `/app/w/${ws.id}/icps`, label: "ICPs" }}
        description={<><Badge tone={icp.status === "active" ? "success" : "neutral"}>{humanize(icp.status)}</Badge>{" "}
          {icp.version ? `Version ${icp.version.version_no}, saved ${formatDateTime(icp.version.created_at)}` : "No version saved yet"}</>}
        actions={<>
          <Button permission="icp.write" loading={status.isPending} onClick={() => status.mutate(next)}
            disabledReason={!icp.version ? "Save a version before activating this profile." : undefined}>
            {next === "active" ? "Activate" : "Archive"}
          </Button>
          <ConfirmDialog danger title={`Delete ${icp.name}?`} confirmLabel="Delete ICP"
            consequence={<p>All its versions and fit scores are removed. Leads stay.</p>}
            trigger={<Button variant="ghost" permission="icp.write">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `icps/${icpId}`));
              toast.success("ICP deleted");
              await refresh();
              await navigate(`/app/w/${ws.id}/icps`);
            }} />
        </>} />
      {pending && icp.latest_job && <Watch jobId={icp.latest_job.id} onDone={refresh} />}
      <Tabs label="ICP sections" value={tab} onValueChange={(v) => setSearch({ tab: v })} tabs={[
        { value: "profile", label: "Profile", content: <Profile icp={icp} onSaved={refresh} /> },
        { value: "market", label: "Market and personas", content: <Market icp={icp} onSaved={refresh} /> },
        { value: "versions", label: "Versions", content: <Versions icp={icp} /> },
        { value: "fit", label: "Fit scores", content: <FitScores icp={icp} /> },
        { value: "lookalikes", label: "Lookalikes", content: <Lookalikes icp={icp} onSeeds={refresh} /> },
        { value: "sources", label: "Sources", content: <Sources icp={icp} onRefreshed={refresh} /> },
      ]} />
    </>
  );
}

/** A generation still running for this ICP; the draft is reviewed in the builder once ready. */
function Watch({ jobId, onDone }: { jobId: string; onDone: () => unknown }) {
  const ws = useWorkspace();
  const job = useJob(jobId);
  if (job.data?.status === "done") {
    return (
      <p className="mb-4 flex flex-wrap items-center gap-3 rounded-panel border border-accent/30 bg-accent-soft px-4 py-3">
        A new draft is ready to review.
        <Button size="sm" asChild><Link to={`/app/w/${ws.id}/icps/new?job=${jobId}`}>Review draft</Link></Button>
        <Button size="sm" variant="ghost" onClick={() => void onDone()}>Dismiss</Button>
      </p>
    );
  }
  if (!job.data || job.data.status === "failed") return null;
  return <Panel className="mb-4"><JobStatus status={job.data.status} since={job.data.created_at} /></Panel>;
}

function Profile({ icp, onSaved }: { icp: IcpDetailData; onSaved: () => unknown }) {
  const ws = useWorkspace();
  const [editing, setEditing] = useState(false);
  const version = icp.version;
  const canWrite = useCan("icp.write");
  const save = async (d: Draft) => {
    await api.post(wsPath(ws.id, `icps/${icp.id}/versions`), {
      attributes: toAttributes(d), weights: d.weights, rationale: version?.rationale,
    });
    toast.success("New version saved");
    await onSaved();
    setEditing(false);
  };
  if (!version && !editing) {
    const jobId = icp.latest_job?.status === "done" ? icp.latest_job.id : null;
    return (
      <Panel flush>
        <EmptyState title="No saved version" description={jobId ? "A draft is waiting for your review." : "Write the criteria yourself, then save version 1."}
          action={<>
            {jobId && canWrite && <Button variant="primary" asChild><Link to={`/app/w/${ws.id}/icps/new?job=${jobId}`}>Review draft</Link></Button>}
            <Button permission="icp.write" onClick={() => setEditing(true)}>Write criteria</Button>
          </>} />
      </Panel>
    );
  }
  if (editing) {
    return (
      <div className="flex max-w-3xl flex-col gap-3">
        <IcpEditor attributes={version?.attributes ?? {}} rationale={version?.rationale}
          weights={version?.weights ?? DEFAULT_WEIGHTS} submitLabel="Save as new version" onSave={save} />
        <div><Button variant="ghost" onClick={() => setEditing(false)}>Cancel editing</Button></div>
      </div>
    );
  }
  return (
    <Panel title="Criteria" actions={<Button permission="icp.write" onClick={() => setEditing(true)}>Edit</Button>}>
      <Criteria version={version!} />
    </Panel>
  );
}

function Criteria({ version }: { version: Version }) {
  const a = version.attributes;
  const rows: [string, string][] = Object.entries(a).filter(([k]) => !k.startsWith("employee_"))
    .map(([k, v]) => [k, (v as string[]).join(", ")]);
  if (a.employee_min || a.employee_max) rows.push(["employee_range", `${a.employee_min ?? 1} to ${a.employee_max ?? "any number of"} employees`]);
  return (
    <dl className="divide-y divide-line">
      {rows.map(([k, v]) => (
        <div key={k} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[12rem_1fr]">
          <dt className="text-muted">{ATTRIBUTE_LABELS[k] ?? humanize(k)}</dt>
          <dd className="min-w-0"><p className="break-words font-medium">{v}</p><RationaleNote item={version.rationale[k]} /></dd>
        </div>
      ))}
    </dl>
  );
}

interface Compare {
  attributes: { attribute: string; before: unknown; after: unknown; changed: boolean; added?: string[]; removed?: string[] }[];
  weights: Record<string, [number, number]>;
}

const show = (v: unknown) => (Array.isArray(v) ? v.join(", ") : v === null || v === undefined ? "–" : String(v));

function Versions({ icp }: { icp: IcpDetailData }) {
  const ws = useWorkspace();
  const versions = useQuery({
    queryKey: ["ws", ws.id, "icps", icp.id, "versions"],
    queryFn: ({ signal }) => api.list<Version>(wsPath(ws.id, `icps/${icp.id}/versions`), { page_size: 100 }, signal),
  });
  const [a, setA] = useState<number>();
  const [b, setB] = useState<number>();
  const list = versions.data?.data ?? [];
  const from = a ?? list[1]?.version_no;
  const to = b ?? list[0]?.version_no;
  const diff = useQuery({
    queryKey: ["ws", ws.id, "icps", icp.id, "compare", from, to],
    enabled: from !== undefined && to !== undefined && from !== to,
    queryFn: ({ signal }) => api.get<Compare>(wsPath(ws.id, `icps/${icp.id}/versions/compare`), { a: from, b: to }, signal),
  });
  if (versions.isPending) return <LoadingBlock />;
  if (versions.error) return <ErrorState error={versions.error} onRetry={() => void versions.refetch()} />;
  if (list.length < 2) {
    return (
      <Panel flush>
        <EmptyState title={list.length ? "Only one version so far" : "No versions yet"} description="Edit the profile and save to create a new version you can compare."
          action={<Button asChild><Link to="?tab=profile">Go to profile</Link></Button>} />
      </Panel>
    );
  }
  const options = list.map((v) => ({ value: String(v.version_no), label: `Version ${v.version_no} (${formatDateTime(v.created_at)})` }));
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-3">
        <SelectField label="From" options={options} value={String(from)} onChange={(e) => setA(Number(e.target.value))} />
        <SelectField label="To" options={options} value={String(to)} onChange={(e) => setB(Number(e.target.value))} />
      </div>
      <Panel flush>
        {from === to ? <p className="p-5 text-muted">Choose two different versions.</p>
          : diff.isPending ? <div className="p-5"><LoadingBlock /></div>
            : diff.error ? <ErrorState error={diff.error} onRetry={() => void diff.refetch()} />
              : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-xl text-left">
                    <caption className="sr-only">Differences between version {from} and version {to}</caption>
                    <thead><tr className="border-b border-line bg-paper text-[13px] text-muted">
                      {["Criterion", `Version ${from}`, `Version ${to}`, "Change"].map((h) => <th key={h} scope="col" className="px-4 py-2 font-medium">{h}</th>)}
                    </tr></thead>
                    <tbody>
                      {diff.data.attributes.map((r) => (
                        <tr key={r.attribute} className="border-b border-line align-top last:border-0">
                          <th scope="row" className="px-4 py-2 font-medium">{ATTRIBUTE_LABELS[r.attribute] ?? humanize(r.attribute)}</th>
                          <td className="px-4 py-2">{show(r.before)}</td>
                          <td className="px-4 py-2">{show(r.after)}</td>
                          <td className="px-4 py-2">
                            {!r.changed ? <span className="text-muted">Same</span> : <>
                              {r.added?.length ? <p className="text-success">Added: {r.added.join(", ")}</p> : null}
                              {r.removed?.length ? <p className="text-danger">Removed: {r.removed.join(", ")}</p> : null}
                              {!r.added && <p className="text-warning">Changed</p>}
                            </>}
                          </td>
                        </tr>
                      ))}
                      {Object.entries(diff.data.weights).map(([k, [x, y]]) => (
                        <tr key={k} className="border-b border-line last:border-0">
                          <th scope="row" className="px-4 py-2 font-medium">Weight: {ATTRIBUTE_LABELS[k] ?? humanize(k)}</th>
                          <td className="px-4 py-2">{x}</td><td className="px-4 py-2">{y}</td><td className="px-4 py-2 text-warning">Changed</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
      </Panel>
    </div>
  );
}

interface Contribution { attribute: string; points: number; detail: string }
interface FitRow { company: Company; score: number; contributions: Contribution[] }

const fitColumns = (base: string): ColumnDef<FitRow>[] => [
  { id: "company", header: "Company", enableHiding: false, cell: ({ row }) =>
    <Link className="font-medium text-accent hover:underline" to={`${base}/companies/${row.original.company.id}`}>{row.original.company.name}</Link> },
  { id: "score", header: "Fit", cell: ({ row }) => <Score value={row.original.score} label="Fit" /> },
  { id: "why", header: "Why", meta: { className: "max-w-md whitespace-normal py-2 text-[13px] text-muted" }, cell: ({ row }) =>
    row.original.contributions.filter((c) => c.points !== 0).map((c) => c.detail).join("; ") || "No matching criteria" },
  { id: "industry", header: "Industry", cell: ({ row }) => row.original.company.industry || "–" },
];

function FitScores({ icp }: { icp: IcpDetailData }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const table = useTableState();
  const [method, setMethod] = useState<"rules" | "embedding">("rules");
  const query = useQuery({
    queryKey: ["ws", ws.id, "icps", icp.id, "scores", method, table.page, table.pageSize],
    enabled: icp.current_version > 0,
    queryFn: ({ signal }) => api.list<FitRow>(wsPath(ws.id, `icps/${icp.id}/scores`),
      { method, page: table.page, page_size: table.pageSize }, signal),
    placeholderData: keepPreviousData,
  });
  const run = useMutation({
    mutationFn: () => api.post<{ scored: number }>(wsPath(ws.id, `icps/${icp.id}/score`), { method }),
    onSuccess: (r) => {
      toast.success("Companies scored", `${r.scored} companies scored against version ${icp.current_version}.`);
      return qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
    onError: (e) => toast.error("Scoring did not run", errorMessage(e)),
  });
  if (!icp.current_version) {
    return <Panel flush><EmptyState title="Save a version first" description="Fit is measured against saved criteria."
      action={<Button asChild><Link to="?tab=profile">Go to profile</Link></Button>} /></Panel>;
  }
  const score = <Button variant="primary" permission="icp.write" loading={run.isPending} onClick={() => run.mutate()}>Score all companies</Button>;
  return (
    <DataTable label="Fit scores" columns={fitColumns(`/app/w/${ws.id}`)} rows={query.data?.data} meta={query.data?.meta} state={table}
      getRowId={(r) => r.company.id} loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
      toolbar={<>
        <select aria-label="Scoring method" className="h-9 rounded-control border border-line-strong bg-surface px-2"
          value={method} onChange={(e) => setMethod(e.target.value as "rules")}>
          <option value="rules">Rules (explainable)</option>
          <option value="embedding">Text similarity</option>
        </select>{score}
      </>}
      empty={{ title: "Not scored yet", description: "Score your companies to rank them by fit.", action: score }} />
  );
}

function Lookalikes({ icp, onSeeds }: { icp: IcpDetailData; onSeeds: () => unknown }) {
  const ws = useWorkspace();
  const table = useTableState();
  const [seeds, setSeeds] = useState(icp.seeds);
  const find = useMutation({
    mutationFn: () => api.post<FitRow[]>(wsPath(ws.id, "lookalikes"),
      { icp_id: icp.id, seed_company_ids: seeds.map((s) => s.id), limit: 50 }),
    onError: (e) => toast.error("No lookalikes", errorMessage(e)),
  });
  const saveSeeds = useMutation({
    mutationFn: () => api.post(wsPath(ws.id, `icps/${icp.id}/seeds`), { company_ids: seeds.map((s) => s.id) }),
    onSuccess: () => {
      toast.success("Seed companies saved");
      return onSeeds();
    },
    onError: (e) => toast.error("Seeds not saved", errorMessage(e)),
  });
  return (
    <div className="flex flex-col gap-4">
      <Panel title="Seed companies" description="Companies most like these, or like this profile when none are chosen.">
        <div className="flex max-w-xl flex-col gap-3">
          <SeedPicker value={seeds} onChange={setSeeds} />
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" loading={find.isPending} onClick={() => find.mutate()}
              disabledReason={!icp.current_version && !seeds.length ? "Save a version or choose seed companies first." : undefined}>Find lookalikes</Button>
            <Button permission="icp.write" loading={saveSeeds.isPending} onClick={() => saveSeeds.mutate()}>Save seeds</Button>
          </div>
        </div>
      </Panel>
      {find.data && (
        <DataTable label="Lookalikes" columns={fitColumns(`/app/w/${ws.id}`)} rows={find.data} state={table} getRowId={(r) => r.company.id}
          empty={{ title: "No similar companies", description: "Import more companies to widen the search.",
            action: <Button asChild><Link to={`/app/w/${ws.id}/import`}>Import companies</Link></Button> }} />
      )}
    </div>
  );
}

function Sources({ icp, onRefreshed }: { icp: IcpDetailData; onRefreshed: () => unknown }) {
  const ws = useWorkspace();
  const check = useMutation({
    mutationFn: () => api.post<{ changed: boolean }>(wsPath(ws.id, `icps/${icp.id}/refresh`)),
    onSuccess: (r) => {
      toast.info(r.changed ? "The website changed" : "No change on the website", r.changed ? "A new draft is being prepared for review." : undefined);
      return onRefreshed();
    },
    onError: (e) => toast.error("Website not checked", errorMessage(e)),
  });
  return (
    <Panel title="What the drafts were based on" actions={
      <Button permission="icp.write" loading={check.isPending} onClick={() => check.mutate()}
        disabledReason={!icp.website_url ? "This profile has no website." : undefined}>Check website for changes</Button>}>
      {icp.sources.length === 0 ? <p className="text-muted">No sources. This profile was written by hand.</p> : (
        <ul className="divide-y divide-line">
          {icp.sources.map((s) => (
            <li key={s.id} className="py-3 first:pt-0 last:pb-0">
              <p className="flex flex-wrap items-center gap-2">
                {safeUrl(s.url)
                  ? <a className="break-all text-accent hover:underline" href={safeUrl(s.url)} target="_blank" rel="noreferrer noopener">{s.url}</a>
                  : <span className="font-medium">{humanize(s.type)}</span>}
                <Badge tone={s.status === "ok" ? "success" : "warning"}>{humanize(s.status)}</Badge>
                <span className="text-[13px] text-muted">{formatDateTime(s.retrieved_at)}</span>
              </p>
              {s.excerpt && <p className="mt-1 line-clamp-3 break-words text-[13px] text-muted">{s.excerpt}</p>}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
