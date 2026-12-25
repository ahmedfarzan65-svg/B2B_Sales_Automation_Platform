/** Pure sequence-graph operations. The server stays the authority on validity (campaigns/graph.py). */
import type { Graph, NodeType, SeqEdge, SeqNode } from "./types";

export type Branch = "next" | "yes" | "no";
export const ADDABLE: NodeType[] = ["email", "wait", "condition", "sms", "linkedin_task", "call_task"];

export const NODE_LABEL: Record<NodeType, string> = {
  start: "Start", email: "Email", wait: "Wait", condition: "Condition", sms: "SMS",
  linkedin_task: "LinkedIn task", call_task: "Call task", end: "End",
};

export const branchOf = (e: SeqEdge): Branch => (e.branch || "next") as Branch;
export const targetOf = (g: Graph, source: string, branch: Branch = "next") =>
  g.edges.find((e) => e.source === source && branchOf(e) === branch)?.target;

function nextId(taken: Set<string>, prefix: string) {
  let i = 1;
  while (taken.has(`${prefix}${i}`)) i += 1;
  taken.add(`${prefix}${i}`);
  return `${prefix}${i}`;
}

export function defaultData(type: NodeType): Record<string, unknown> {
  switch (type) {
    case "email": return { subject: "", body: "" };
    case "wait": return { days: 3 };
    case "condition": return { on: "reply" };
    case "sms": return { body: "" };
    case "linkedin_task": return { title: "Connect on LinkedIn" };
    case "call_task": return { title: "Call the prospect" };
    default: return {};
  }
}

const edge = (taken: Set<string>, source: string, target: string, branch: Branch): SeqEdge =>
  ({ id: nextId(taken, "e"), source, target, branch: branch === "next" ? null : branch });

/** Splices a new step into the connection leaving `source` on `branch`. */
export function insertStep(g: Graph, source: string, branch: Branch, type: NodeType): { graph: Graph; id: string } {
  const ids = new Set(g.nodes.map((n) => n.id));
  const edgeIds = new Set(g.edges.map((e) => e.id));
  const id = nextId(ids, "n");
  const nodes: SeqNode[] = [...g.nodes, { id, type, data: defaultData(type) }];
  let after = targetOf(g, source, branch);
  const newEnd = () => {
    const endId = nextId(ids, "end");
    nodes.push({ id: endId, type: "end", data: {} });
    return endId;
  };
  if (!after) after = newEnd();
  const edges = g.edges.filter((e) => !(e.source === source && branchOf(e) === branch));
  edges.push(edge(edgeIds, source, id, branch));
  if (type === "condition") {
    edges.push(edge(edgeIds, id, after, "yes"), edge(edgeIds, id, newEnd(), "no"));
  } else {
    edges.push(edge(edgeIds, id, after, "next"));
  }
  return { graph: layout({ nodes, edges }), id };
}

/** Removes a step, reconnects what pointed at it, and drops whatever becomes unreachable. */
export function removeStep(g: Graph, id: string): Graph {
  const node = g.nodes.find((n) => n.id === id);
  if (!node || node.type === "start" || node.type === "end") return g;
  const after = node.type === "condition" ? targetOf(g, id, "yes") : targetOf(g, id);
  const edges = g.edges
    .filter((e) => e.source !== id)
    .flatMap((e) => (e.target !== id ? [e] : after ? [{ ...e, target: after }] : []));
  const nodes = g.nodes.filter((n) => n.id !== id);
  const seen = new Set<string>();
  const queue = nodes.filter((n) => n.type === "start").map((n) => n.id);
  while (queue.length) {
    const cur = queue.pop()!;
    if (seen.has(cur)) continue;
    seen.add(cur);
    for (const e of edges) if (e.source === cur) queue.push(e.target);
  }
  // Steps that were only reachable through the removed branch go with it.
  const hadPath = reachable(g);
  const keep = nodes.filter((n) => seen.has(n.id) || !hadPath.has(n.id));
  const kept = new Set(keep.map((n) => n.id));
  return layout({ nodes: keep, edges: edges.filter((e) => kept.has(e.source) && kept.has(e.target)) });
}

function reachable(g: Graph) {
  const seen = new Set<string>();
  const queue = g.nodes.filter((n) => n.type === "start").map((n) => n.id);
  while (queue.length) {
    const cur = queue.pop()!;
    if (seen.has(cur)) continue;
    seen.add(cur);
    for (const e of g.edges) if (e.source === cur) queue.push(e.target);
  }
  return seen;
}

/** Replaces the connection leaving source/branch. Refuses connections that would make a loop. */
export function connect(g: Graph, source: string, branch: Branch, target: string): Graph {
  const seen = new Set<string>();
  const queue = [target];
  while (queue.length) {
    const cur = queue.pop()!;
    if (cur === source) return g;
    if (seen.has(cur)) continue;
    seen.add(cur);
    for (const e of g.edges) if (e.source === cur) queue.push(e.target);
  }
  const edgeIds = new Set(g.edges.map((e) => e.id));
  const edges = g.edges.filter((e) => !(e.source === source && branchOf(e) === branch));
  return { nodes: g.nodes, edges: [...edges, edge(edgeIds, source, target, branch)] };
}

export const updateData = (g: Graph, id: string, data: Record<string, unknown>): Graph =>
  ({ ...g, nodes: g.nodes.map((n) => (n.id === id ? { ...n, data } : n)) });

export const COLUMN = 290;
export const ROW = 150;

/** Top-down tree layout: depth is the longest path from the start, leaves get their own column. */
export function layout(g: Graph): Graph {
  const out = (id: string) => ["next", "yes", "no"].flatMap((b) => targetOf(g, id, b as Branch) ?? []);
  const depth = new Map<string, number>();
  const column = new Map<string, number>();
  let leaf = 0;
  const walkDepth = (id: string, d: number, path: Set<string>) => {
    if (path.has(id) || (depth.get(id) ?? -1) >= d) return;
    depth.set(id, d);
    path.add(id);
    for (const t of out(id)) walkDepth(t, d + 1, path);
    path.delete(id);
  };
  const place = (id: string): number => {
    const done = column.get(id);
    if (done !== undefined) return done;
    column.set(id, leaf); // guards against loops
    const children = out(id);
    const x = children.length ? children.map(place).reduce((a, b) => a + b, 0) / children.length : leaf++;
    column.set(id, x);
    return x;
  };
  const roots = g.nodes.filter((n) => n.type === "start");
  for (const r of roots) { walkDepth(r.id, 0, new Set()); place(r.id); }
  let orphanRow = 0;
  return {
    edges: g.edges,
    nodes: g.nodes.map((n) => {
      const x = column.get(n.id);
      return { ...n, position: x === undefined
        ? { x: (leaf + 0.5) * COLUMN, y: orphanRow++ * ROW }
        : { x: x * COLUMN, y: (depth.get(n.id) ?? 0) * ROW } };
    }),
  };
}

export const hasPositions = (g: Graph) =>
  g.nodes.every((n) => n.position) && new Set(g.nodes.map((n) => `${n.position?.x}:${n.position?.y}`)).size === g.nodes.length;

/** One line that says what a step does. */
export function summarise(n: SeqNode): string {
  const d = n.data;
  const s = (v: unknown) => (typeof v === "string" ? v : "");
  switch (n.type) {
    case "email": return s(d.subject) || (d.template_id ? "Uses a saved template" : s(d.body).slice(0, 60) || "No message yet");
    case "wait": return `${String(d.days ?? "?")} ${Number(d.days) === 1 ? "day" : "days"}`;
    case "condition": return ({ open: "Opened?", click: "Clicked?", reply: "Replied?", bounce: "Bounced?" } as Record<string, string>)[s(d.on)] ?? "Choose what to check";
    case "sms": return s(d.body).slice(0, 60) || "No message yet";
    case "linkedin_task":
    case "call_task": return s(d.title) || "No title yet";
    case "start": return "Enrolment begins";
    default: return "Sequence stops here";
  }
}

/** Server messages name steps by id; this finds which steps each message is about. */
export function errorsByNode(g: Graph, errors: string[]) {
  const map = new Map<string, string[]>();
  for (const message of errors) {
    for (const n of g.nodes) {
      if (new RegExp(`\\b(step|Step|Condition) ${n.id}\\b`).test(message)) map.set(n.id, [...(map.get(n.id) ?? []), message]);
    }
  }
  return map;
}

/** Depth-first order with indentation level, for the step list. */
export function outline(g: Graph): { node: SeqNode; level: number; branch: Branch; parent: string | null }[] {
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  const rows: ReturnType<typeof outline> = [];
  const seen = new Set<string>();
  const visit = (id: string, level: number, branch: Branch, parent: string | null) => {
    const node = byId.get(id);
    if (!node) return;
    rows.push({ node, level, branch, parent });
    if (seen.has(id)) return;
    seen.add(id);
    if (node.type === "condition") {
      for (const b of ["yes", "no"] as const) {
        const t = targetOf(g, id, b);
        if (t) visit(t, level + 1, b, id);
      }
    } else {
      const t = targetOf(g, id);
      if (t) visit(t, level, "next", id);
    }
  };
  for (const n of g.nodes.filter((x) => x.type === "start")) visit(n.id, 0, "next", null);
  for (const n of g.nodes) if (!seen.has(n.id) && !rows.some((r) => r.node.id === n.id)) rows.push({ node: n, level: 0, branch: "next", parent: null });
  return rows;
}

/** Linear sequences can be edited in the wizard; branching ones only on the canvas. */
export function linearSteps(g: Graph): SeqNode[] | null {
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  const steps: SeqNode[] = [];
  let cur = g.nodes.find((n) => n.type === "start")?.id;
  const seen = new Set<string>();
  while (cur && !seen.has(cur)) {
    seen.add(cur);
    const node = byId.get(cur);
    if (!node) return null;
    if (node.type === "end") return seen.size === g.nodes.length ? steps : null;
    if (node.type === "condition") return null;
    if (node.type !== "start") steps.push(node);
    cur = targetOf(g, cur);
  }
  return null;
}
