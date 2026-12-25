import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useWorkspace } from "@/auth/workspace";
import {
  Button, controlStyles, DataTable, Dialog, ErrorState, FigureStrip, FormError, LoadingBlock, PageHeader, StatFigure, Tabs, TextField, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, formatMoney } from "@/lib/format";
import { Board } from "./Board";
import { DealDialog } from "./DealDialog";
import { useMoveDeal } from "./move";
import { usePipelines } from "./queries";
import { StageDialog } from "./StageDialog";
import type { Deal, Pipeline as PipelineT } from "./types";

interface Forecast { open_count: number; open_value: number; weighted_value: number; won_value: number; lost_value: number }

export default function Pipeline() {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const pipelines = usePipelines();
  const pipeline = pipelines.data?.find((p) => p.id === search.get("pipeline")) ?? pipelines.data?.[0];
  const view = search.get("view") === "list" ? "list" : "board";
  const setParam = (key: string, value: string) => setSearch((prev) => {
    const next = new URLSearchParams(prev);
    next.set(key, value);
    next.delete("page");
    return next;
  }, { replace: true });
  const href = (deal: Deal) => workspaceHref(ws.id, `pipeline/deals/${deal.id}`);
  const stages = [...(pipeline?.stages ?? [])].sort((a, b) => a.sort_order - b.sort_order);
  const forecast = useQuery({
    queryKey: ["ws", ws.id, "forecast", pipeline?.id],
    queryFn: ({ signal }) => api.get<Forecast>(wsPath(ws.id, "forecast"), { pipeline_id: pipeline!.id }, signal),
    enabled: Boolean(pipeline),
  });

  const header = (
    <PageHeader title="Pipeline" description="Where every deal stands, and what it is worth."
      actions={pipeline && (
        <>
          {pipelines.data!.length > 1 && (
            <select aria-label="Pipeline" value={pipeline.id} onChange={(e) => setParam("pipeline", e.target.value)} className={cn(controlStyles, "h-9 w-auto")}>
              {pipelines.data!.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          )}
          <NewPipeline onCreated={(p) => { void pipelines.refetch(); setParam("pipeline", p.id); }} />
          <StageDialog pipeline={pipeline} />
          <DealDialog stages={stages} onSaved={(d) => void navigate(href(d))}
            trigger={<Button variant="primary" permission="crm.write"><Plus />New deal</Button>} />
        </>
      )} />
  );
  if (pipelines.isPending) return <>{header}<LoadingBlock rows={6} /></>;
  if (pipelines.isError || !pipeline) return <>{header}<ErrorState error={pipelines.error ?? new Error("No pipeline is available.")} onRetry={() => void pipelines.refetch()} /></>;

  return (
    <>
      {header}
      <FigureStrip className="mb-5">
        <StatFigure label="Open deals" value={forecast.data?.open_count} loading={forecast.isPending} />
        <StatFigure label="Open value" value={forecast.data && formatMoney(forecast.data.open_value)} loading={forecast.isPending} />
        <StatFigure label="Weighted forecast" value={forecast.data && formatMoney(forecast.data.weighted_value)} loading={forecast.isPending} note="Value times stage probability" />
        <StatFigure label="Won" value={forecast.data && formatMoney(forecast.data.won_value)} loading={forecast.isPending} />
      </FigureStrip>
      <Tabs label="Pipeline view" value={view} onValueChange={(v) => setParam("view", v)} tabs={[
        { value: "board", label: "Board", content: <BoardView pipeline={pipeline} href={href} /> },
        { value: "list", label: "List", content: <ListView pipeline={pipeline} href={href} /> },
      ]} />
    </>
  );
}

function BoardView({ pipeline, href }: { pipeline: PipelineT; href: (d: Deal) => string }) {
  const ws = useWorkspace();
  const key = ["ws", ws.id, "deals", "board", pipeline.id];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.list<Deal>(wsPath(ws.id, "deals"), { pipeline_id: pipeline.id, page_size: 200 }, signal),
  });
  const move = useMoveDeal(key);
  if (query.isPending) return <LoadingBlock rows={6} />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const stages = [...pipeline.stages].sort((a, b) => a.sort_order - b.sort_order);
  return (
    <>
      {query.data.meta.total === 0 && <p className="mb-3">No deals yet. Use New deal to add the first one; you need a company and at least one contact.</p>}
      {query.data.meta.total > query.data.data.length && (
        <p className="mb-3 text-warning">Showing the newest {query.data.data.length} of {query.data.meta.total} deals. Use the list view to see them all.</p>
      )}
      <Board stages={stages} deals={query.data.data} href={href} onMove={(deal, stage) => move.mutate({ deal, stage })} />
    </>
  );
}

function ListView({ pipeline, href }: { pipeline: PipelineT; href: (d: Deal) => string }) {
  const ws = useWorkspace();
  const table = useTableState({ filterKeys: ["stage_id"], defaultOrdering: "-created_at" });
  const query = useQuery({
    queryKey: ["ws", ws.id, "deals", "list", pipeline.id, table.params],
    queryFn: ({ signal }) => api.list<Deal>(wsPath(ws.id, "deals"), { ...table.params, pipeline_id: pipeline.id }, signal),
    placeholderData: keepPreviousData,
  });
  const columns: ColumnDef<Deal>[] = [
    { id: "name", header: "Deal", enableHiding: false, meta: { sortKey: "name" }, cell: ({ row }) => <Link to={href(row.original)} className="font-medium text-accent hover:underline">{row.original.name}</Link> },
    { id: "company", header: "Company", cell: ({ row }) => row.original.company.name },
    { id: "stage", header: "Stage", cell: ({ row }) => row.original.stage.name },
    { id: "value", header: "Value", meta: { sortKey: "value", align: "right" }, cell: ({ row }) => formatMoney(Number(row.original.value), row.original.currency) },
    { id: "close", header: "Close date", meta: { sortKey: "close_date" }, cell: ({ row }) => formatDate(row.original.close_date) },
    { id: "owner", header: "Owner", cell: ({ row }) => row.original.owner?.name ?? "Unassigned" },
  ];
  return (
    <DataTable label="Deals" columns={columns} rows={query.data?.data} meta={query.data?.meta} state={table} getRowId={(d) => d.id}
      loading={query.isPending} fetching={query.isFetching} error={query.error} onRetry={() => void query.refetch()}
      searchPlaceholder="Search deals" storageKey="deals"
      filters={[{ key: "stage_id", label: "Stage", options: pipeline.stages.map((s) => ({ value: s.id, label: s.name })) }]}
      empty={{ title: "No deals yet", description: "Use New deal above to add the first one." }} />
  );
}

function NewPipeline({ onCreated }: { onCreated: (p: PipelineT) => void }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return setError("Name the pipeline.");
    setBusy(true);
    try {
      const made = await api.post<PipelineT>(wsPath(ws.id, "pipelines"), { name: name.trim() });
      setOpen(false);
      setName("");
      onCreated(made);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); setError(undefined); }} title="New pipeline" description="It starts with the standard stages, which you can change."
      trigger={<Button permission="crm.write">New pipeline</Button>}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={error} />
        <TextField label="Name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        <Button type="submit" variant="primary" loading={busy}>Create pipeline</Button>
      </form>
    </Dialog>
  );
}
