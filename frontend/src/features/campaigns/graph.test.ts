import { describe, expect, it } from "vitest";

import { connect, errorsByNode, insertStep, layout, linearSteps, outline, removeStep, targetOf } from "./graph";
import type { Graph } from "./types";

const base: Graph = {
  nodes: [{ id: "start", type: "start", data: {} }, { id: "end", type: "end", data: {} }],
  edges: [{ id: "e1", source: "start", target: "end", branch: null }],
};

describe("sequence graph", () => {
  it("splices steps and builds both condition paths", () => {
    const a = insertStep(base, "start", "next", "email");
    const b = insertStep(a.graph, a.id, "next", "condition");
    expect(targetOf(b.graph, a.id)).toBe(b.id);
    expect(targetOf(b.graph, b.id, "yes")).toBe("end");
    expect(targetOf(b.graph, b.id, "no")).toMatch(/^end\d/);
    expect(linearSteps(a.graph)).toHaveLength(1);
    expect(linearSteps(b.graph)).toBeNull();
  });

  it("removing a condition drops the orphaned no branch and reconnects the yes path", () => {
    const a = insertStep(base, "start", "next", "condition");
    const b = insertStep(a.graph, a.id, "no", "wait");
    const g = removeStep(b.graph, a.id);
    expect(g.nodes.map((n) => n.id).sort()).toEqual(["end", "start"]);
    expect(targetOf(g, "start")).toBe("end");
  });

  it("refuses loops and lays out without overlaps", () => {
    const a = insertStep(base, "start", "next", "email");
    const b = insertStep(a.graph, a.id, "next", "condition");
    expect(connect(b.graph, b.id, "no", a.id)).toBe(b.graph);
    const pos = layout(b.graph).nodes.map((n) => `${n.position!.x}:${n.position!.y}`);
    expect(new Set(pos).size).toBe(pos.length);
    expect(outline(b.graph).map((r) => r.node.id)).toContain(b.id);
  });

  it("attaches server messages to the named step", () => {
    const g = insertStep(base, "start", "next", "email").graph;
    expect(errorsByNode(g, ["Email step n1 needs a message.", "Choose an audience list."]).get("n1")).toHaveLength(1);
  });
});
