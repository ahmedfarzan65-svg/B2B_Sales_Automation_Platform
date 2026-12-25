import "@xyflow/react/dist/style.css";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  applyNodeChanges, Background, BackgroundVariant, Controls, MarkerType, ReactFlow, type Edge,
} from "@xyflow/react";
import { LayoutGrid, Plus, Trash2, Undo2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Button, ErrorState, LoadingBlock, Menu, MenuItem, PageHeader, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import {
  ADDABLE, branchOf, connect, errorsByNode, hasPositions, insertStep, layout, NODE_LABEL, outline, removeStep, summarise, updateData,
  type Branch,
} from "./graph";
import { NodeInspector } from "./NodeInspector";
import { NODE_ICON, NODE_STYLE, StepNodeView, type StepNode } from "./nodes";
import type { CampaignDetail, Graph, Report } from "./types";

const nodeTypes = { step: StepNodeView };

export default function SequencePage() {
  const ws = useWorkspace();
  const { campaignId = "" } = useParams();
  const query = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaignId],
    queryFn: ({ signal }) => api.get<CampaignDetail>(wsPath(ws.id, `campaigns/${campaignId}`), undefined, signal),
  });
  if (query.isPending) return <LoadingBlock label="Loading sequence" />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return <SequenceEditor key={campaignId} campaign={query.data} />;
}

export function SequenceEditor({ campaign }: { campaign: CampaignDetail }) {
  const ws = useWorkspace();
  const canWrite = useCan("campaigns.write");
  const qc = useQueryClient();
  const navigate = useNavigate();
  const editable = canWrite && ["draft", "paused", "scheduled"].includes(campaign.status);
  const [graph, setGraph] = useState<Graph>(() => (hasPositions(campaign.graph) ? campaign.graph : layout(campaign.graph)));
  const [history, setHistory] = useState<Graph[]>([]);
  const [saved, setSaved] = useState(() => JSON.stringify(graph));
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<"canvas" | "list">(() => (window.matchMedia?.("(max-width: 767px)").matches ? "list" : "canvas"));
  const [report, setReport] = useState<Report | null>(null);
  const dirty = JSON.stringify(graph) !== saved;
  const byNode = useMemo(() => errorsByNode(graph, report?.errors ?? []), [graph, report]);
  const node = graph.nodes.find((n) => n.id === selected);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const change = (next: Graph) => {
    if (next === graph) return;
    setHistory((h) => [...h.slice(-49), graph]);
    setGraph(next);
    setReport(null);
  };
  const add = (source: string, branch: Branch, type: (typeof ADDABLE)[number]) => {
    const r = insertStep(graph, source, branch, type);
    change(r.graph);
    setSelected(r.id);
  };

  const save = useMutation({
    mutationFn: async () => {
      await api.patch(wsPath(ws.id, `campaigns/${campaign.id}`), { graph });
      return api.post<Report>(wsPath(ws.id, `campaigns/${campaign.id}/validate`));
    },
    onSuccess: async (r) => {
      setSaved(JSON.stringify(graph));
      setReport(r);
      if (r.valid) toast.success("Sequence saved", "No problems found.");
      else toast.info("Sequence saved", "Fix the listed problems before scheduling.");
      await qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns", campaign.id] });
    },
    onError: (e) => toast.error("Sequence not saved", errorMessage(e)),
  });

  const nodes: StepNode[] = graph.nodes.map((n) => ({
    id: n.id, type: "step", position: n.position ?? { x: 0, y: 0 }, selected: n.id === selected,
    data: { step: n, errors: byNode.get(n.id) ?? [] },
    ariaLabel: `${NODE_LABEL[n.type]} ${n.id}: ${summarise(n)}`,
  }));
  const edges: Edge[] = graph.edges.map((e) => ({
    id: e.id, source: e.source, target: e.target, sourceHandle: branchOf(e), type: "smoothstep",
    label: e.branch ? (e.branch === "yes" ? "Yes" : "No") : undefined,
    markerEnd: { type: MarkerType.ArrowClosed, color: "var(--color-text-secondary)" },
    style: { stroke: e.branch === "yes" ? "var(--color-success)" : "var(--color-text-secondary)", strokeWidth: 1.5 },
    labelStyle: { fill: "var(--color-text-primary)", fontSize: 12, fontWeight: 600 },
    labelBgStyle: { fill: "var(--color-background-surface)", stroke: "var(--color-border)" }, labelBgPadding: [6, 3], labelBgBorderRadius: 4,
  }));

  const addMenu = (source: string, branch: Branch, label: string) => (
    <Menu key={branch} trigger={<Button size="sm"><Plus />{label}</Button>}>
      {ADDABLE.map((t) => <MenuItem key={t} onSelect={() => add(source, branch, t)}>{NODE_LABEL[t]}</MenuItem>)}
    </Menu>
  );
  const startId = graph.nodes.find((n) => n.type === "start")?.id ?? "start";

  return (
    <>
      <PageHeader title={`Sequence: ${campaign.name}`} back={{ to: `/app/w/${ws.id}/campaigns/${campaign.id}`, label: "Campaign" }}
        description={editable ? "Select a step to edit it, or add one after it." : canWrite ? "Pause the campaign to edit its sequence." : "You can view this sequence."}
        actions={
          <>
            <Button variant="ghost" onClick={() => {
              const prev = history.at(-1);
              if (prev) { setGraph(prev); setHistory((h) => h.slice(0, -1)); setReport(null); }
            }} disabled={!history.length}><Undo2 />Undo</Button>
            <Button permission="campaigns.write" loading={save.isPending} variant="primary"
              disabledReason={!editable && canWrite ? "Pause the campaign first." : undefined}
              onClick={() => save.mutate()}>Save and check</Button>
            <Button disabledReason={dirty ? "Save the sequence first." : undefined}
              onClick={() => void navigate(`/app/w/${ws.id}/campaigns/${campaign.id}/review`)}>Review and schedule</Button>
          </>
        } />

      <p role="status" className="sr-only">{dirty ? "Unsaved changes" : "All changes saved"}</p>
      {report && (
        <section aria-label="Check result" className={cn("mb-4 rounded-panel border px-4 py-3",
          report.valid ? "border-success/30 bg-success-soft" : "border-danger/30 bg-danger-soft")}>
          <p className="font-medium">{report.valid ? "Ready to schedule." : `${report.errors.length} problem${report.errors.length === 1 ? "" : "s"} to fix`}</p>
          <ul className="mt-1 list-disc pl-5">
            {report.errors.map((e) => <li key={e} className="text-danger">{e}</li>)}
            {report.warnings.map((e) => <li key={e} className="text-warning">{e}</li>)}
          </ul>
        </section>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div role="group" aria-label="View" className="inline-flex rounded-control border border-line-strong bg-surface p-0.5">
          {(["canvas", "list"] as const).map((v) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
              className={cn("rounded-control px-3 py-1", view === v ? "bg-navy text-white" : "text-muted hover:text-ink")}>
              {v === "canvas" ? "Canvas" : "Step list"}
            </button>
          ))}
        </div>
        {view === "canvas" && editable && <Button size="sm" variant="ghost" onClick={() => change(layout(graph))}><LayoutGrid />Tidy layout</Button>}
        {editable && !node && addMenu(startId, "next", "Add first step")}
        {dirty && <span className="text-[13px] text-warning">Unsaved changes</span>}
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        {view === "canvas" ? (
          <div className="h-[68vh] min-h-96 overflow-hidden rounded-panel border border-line bg-paper" aria-label="Sequence canvas" role="group">
            <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ maxZoom: 1, padding: 0.2 }}
              minZoom={0.3} nodesDraggable={editable} nodesConnectable={editable} deleteKeyCode={null}
              onNodeClick={(_, n) => setSelected(n.id)} onPaneClick={() => setSelected(null)}
              onNodesChange={(changes) => {
                const picked = changes.find((c) => c.type === "select" && c.selected);
                if (picked && picked.type === "select") setSelected(picked.id);
                if (changes.some((c) => c.type === "position")) {
                  const moved = applyNodeChanges(changes, nodes);
                  setGraph((g) => ({ ...g, nodes: g.nodes.map((n) => ({ ...n, position: moved.find((m) => m.id === n.id)?.position ?? n.position })) }));
                }
              }}
              onConnect={(c) => change(connect(graph, c.source, (c.sourceHandle ?? "next") as Branch, c.target))}>
              <Background variant={BackgroundVariant.Dots} gap={20} size={1.5} color="var(--color-border-emphasized)" />
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
        ) : (
          <ol aria-label="Sequence steps" className="min-w-0 rounded-panel border border-line bg-surface">
            {outline(graph).map(({ node: n, level, branch }, i) => {
              const Icon = NODE_ICON[n.type];
              const errors = byNode.get(n.id);
              return (
                <li key={`${n.id}-${i}`} className="border-b border-line last:border-0">
                  <button type="button" aria-current={selected === n.id || undefined} onClick={() => setSelected(n.id)}
                    className={cn("flex w-full items-center gap-3 px-3 py-2.5 text-left hover:bg-paper", selected === n.id && "bg-accent-soft")}
                    style={{ paddingLeft: `${0.75 + level * 1.5}rem` }}>
                    {branch !== "next" && <span className="w-8 shrink-0 text-xs font-medium text-muted">{branch === "yes" ? "Yes" : "No"}</span>}
                    <span className={cn("grid size-7 shrink-0 place-items-center rounded-control", NODE_STYLE[n.type].tile)}><Icon className="size-4" aria-hidden /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{NODE_LABEL[n.type]} <span className="text-xs font-normal text-muted">{n.id}</span></span>
                      <span className="block truncate text-[13px] text-muted" title={summarise(n)}>{summarise(n)}</span>
                      {errors && <span className="block text-[13px] text-danger">{errors.join(" ")}</span>}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        )}
        <aside aria-label="Step settings" className="min-w-0 self-start rounded-panel border border-line bg-surface lg:max-h-[68vh] lg:overflow-y-auto">
          {node ? (
            <div className="flex flex-col gap-4 p-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-lg">{NODE_LABEL[node.type]} <span className="font-sans text-xs font-normal text-muted">{node.id}</span></h2>
                {editable && node.type !== "start" && node.type !== "end" && (
                  <Button size="sm" variant="ghost" onClick={() => { change(removeStep(graph, node.id)); setSelected(null); }}>
                    <Trash2 />Remove
                  </Button>
                )}
              </div>
              {editable && node.type !== "end" && (
                <div className="flex flex-wrap gap-2">
                  {node.type === "condition"
                    ? [addMenu(node.id, "yes", "Add on yes path"), addMenu(node.id, "no", "Add on no path")]
                    : addMenu(node.id, "next", "Add step after")}
                </div>
              )}
              <NodeInspector key={node.id} node={node} readOnly={!editable}
                onChange={(data) => change(updateData(graph, node.id, data))} />
            </div>
          ) : (
            <p className="p-4 text-muted">Select a step to see its settings. You can also drag between connection points to rewire a branch.</p>
          )}
        </aside>
      </div>
    </>
  );
}
