import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceContext, type Workspace } from "@/auth/workspace";
import { resetCsrf } from "@/lib/api";
import { createQueryClient } from "@/lib/queryClient";
import { ApprovalCard } from "../strategist/ApprovalCard";
import type { Approval } from "../strategist/types";
import KillSwitch from "../platform/KillSwitch";
import Pipeline from "./Pipeline";

const stage = (id: string, name: string, sort_order: number) => ({ id, name, sort_order, probability: "10.00", kind: "open" });
const stages = [stage("s1", "Lead in", 0), stage("s2", "Qualified", 1)];
const deal = {
  id: "d1", name: "Annual licence", value: "100.00", currency: "USD", close_date: null, company: { id: "c1", name: "Northwind" },
  stage: stages[0], owner: null, contacts: [], stage_changed_at: "2026-01-01T00:00:00Z", created_at: "2026-01-01T00:00:00Z",
};
const sent: { method: string; url: string; body: unknown }[] = [];
const reply = (data: unknown, meta?: unknown) => Promise.resolve(new Response(JSON.stringify({ data, meta })));

beforeEach(() => {
  resetCsrf();
  sent.length = 0;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/auth/csrf")) return reply({ csrf_token: "t" });
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      sent.push({ method, url, body: JSON.parse(String(init?.body)) });
      return reply({ status: "executed" });
    }
    const meta = { page: 1, page_size: 200, total: 1, pages: 1 };
    if (url.includes("/pipelines")) return reply([{ id: "p1", name: "Sales pipeline", is_default: true, stages }], meta);
    // The server reflects an accepted move on the next read.
    if (url.includes("/deals")) return reply([sent.length ? { ...deal, stage: stages[1] } : deal], meta);
    if (url.includes("/forecast")) return reply({ open_count: 1, open_value: 100, weighted_value: 10, won_value: 0, lost_value: 0 });
    if (url.includes("/platform/me")) return reply({ staff_role: "admin" });
    if (url.includes("/platform/kill-switch")) return reply({ active: false, reason: "" });
    return reply([]);
  }));
});

const workspace = (permissions: string[]) => ({ id: "w1", name: "Test", permissions, current_user_role: "owner" }) as unknown as Workspace;

function show(node: React.ReactNode, permissions = ["crm.write", "strategist.approve"]) {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <WorkspaceContext.Provider value={workspace(permissions)}>
        <MemoryRouter>{node}</MemoryRouter>
      </WorkspaceContext.Provider>
    </QueryClientProvider>,
  );
}

describe("pipeline board", () => {
  it("moves a deal with the keyboard and guards against stale stages", async () => {
    show(<Pipeline />);
    (await screen.findByRole("link", { name: "Annual licence" })).focus();
    await userEvent.keyboard("{Alt>}{ArrowRight}{/Alt}");
    await vi.waitFor(() => expect(sent[0]?.body).toEqual({ stage_id: "s2", expected_stage_id: "s1", source: "board" }));
    expect(await within(screen.getByRole("region", { name: "Qualified" })).findByText("Annual licence")).toBeInTheDocument();
  });

  it("does not let a viewer move deals", async () => {
    show(<Pipeline />, ["crm.read"]);
    (await screen.findByRole("link", { name: "Annual licence" })).focus();
    await userEvent.keyboard("{Alt>}{ArrowRight}{/Alt}");
    expect(sent).toHaveLength(0);
  });
});

describe("approvals", () => {
  const approval: Approval = {
    id: "a1", run_id: "r1", goal: "Tidy up", action_type: "move_deal", fingerprint: "abc", status: "pending", comment: "",
    reviewed_by: null, reviewed_at: null, created_at: "2026-01-01T00:00:00Z",
    proposed_payload: { tool: "move_deal", args: {}, reason: "Stale" },
    preview: { before: { stage: "Lead in" }, after: { stage: "Qualified" } },
  };
  it("shows the diff and sends the fingerprint only after confirmation", async () => {
    show(<ApprovalCard approval={approval} />);
    expect(screen.getByRole("cell", { name: "Qualified" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(sent).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Approve and apply" }));
    await vi.waitFor(() => expect(sent[0]?.body).toEqual({ fingerprint: "abc" }));
  });
});

describe("kill switch", () => {
  it("needs the exact phrase and a reason", async () => {
    show(<KillSwitch />);
    await userEvent.click(await screen.findByRole("button", { name: "Turn on kill switch" }));
    const confirm = screen.getByRole("button", { name: "Stop everything" });
    expect(confirm).toHaveAttribute("aria-disabled", "true");
    await userEvent.type(screen.getByLabelText(/to confirm/), "STOP ALL SENDING");
    await userEvent.type(screen.getByLabelText("Reason"), "Abuse spike");
    await userEvent.click(confirm);
    await vi.waitFor(() => expect(sent[0]?.body).toEqual({ active: true, reason: "Abuse spike" }));
  });
});
