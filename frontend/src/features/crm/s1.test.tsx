import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceContext, type Workspace } from "@/auth/workspace";
import { resetCsrf } from "@/lib/api";
import { createQueryClient } from "@/lib/queryClient";
import { CostsTab, ExperimentsTab } from "../analytics/Experiments";
import { Blocklist } from "../deliverability/Blocklist";
import { RampPanel } from "../deliverability/Ramp";
import { MarketPreview } from "../icps/Market";
import type { IcpDetailData } from "../icps/model";
import Suppressions from "../platform/Suppressions";
import Automations from "./Automations";

const sent: { method: string; url: string; body: unknown }[] = [];
const reply = (data: unknown, meta?: unknown) => Promise.resolve(new Response(JSON.stringify({ data, meta })));
const counts = { contacts: 3, verified_email: 2, already_leads: 1 };

beforeEach(() => {
  resetCsrf();
  sent.length = 0;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/auth/csrf")) return reply({ csrf_token: "t" });
    const method = init?.method ?? "GET";
    if (method !== "GET") {
      sent.push({ method, url, body: JSON.parse(String(init?.body ?? "{}")) });
      return reply({ id: "new" });
    }
    const meta = { page: 1, page_size: 50, total: 1, pages: 1 };
    if (url.includes("/market-preview")) {
      return reply({ note: "Counts only the 4 companies already in this workspace.", companies_checked: 4, matching_companies: 2,
        all_contacts: counts, target_contacts: null, personas: [{ name: "Finance lead", ...counts }] });
    }
    if (url.includes("/analytics/experiments")) {
      return reply({ min_per_variant: 30, tests: [{ campaign_id: "c", campaign: "Spring", node_id: "n1", leader: "B",
        variants: [{ variant: "A", sent: 10, replied: 1, reply_rate: 10 }, { variant: "B", sent: 10, replied: 4, reply_rate: 40 }],
        comparisons: [{ variant: "A", p_value: null, verdict: "not_enough_data" }] }] });
    }
    if (url.includes("/analytics/costs")) {
      return reply({ costs: { enrichment: 4, ai: 0, other: 0, total: 4 }, counts: { lead: 2, reply: 0, meeting: 0 },
        per: { lead: 2, reply: null, meeting: null }, notes: ["Sandbox prices are simulated."] });
    }
    if (url.includes("/ramp")) {
      return reply({ daily_limit: 30, warmup_start: 10, warmup_step: 5, full_volume_on_day: 5, total: 25,
        days: [{ day: 1, date: "2026-01-01", cap: 10 }, { day: 2, date: "2026-01-02", cap: 15 }] });
    }
    if (url.includes("/platform/me")) return reply({ staff_role: "admin" });
    if (url.includes("/platform/suppressions")) {
      return reply([{ id: "e1", email: "gone@example.org", reason: "complaint", source: "x", created_at: "2026-01-01T00:00:00Z" }], meta);
    }
    if (url.includes("/automations")) {
      return reply([{ id: "r1", name: "Follow up", trigger: "lead_created", conditions: {}, enabled: true, run_count: 0,
        last_run_at: null, last_error: "", actions: [{ type: "set_lead_status", status: "contacted" }] }], meta);
    }
    return reply([], meta);
  }));
});

function show(node: React.ReactNode, permissions = ["workspace.configure", "deliverability.manage", "icp.write"]) {
  const workspace = { id: "w1", name: "Test", permissions, current_user_role: "owner" } as unknown as Workspace;
  render(
    <QueryClientProvider client={createQueryClient()}>
      <WorkspaceContext.Provider value={workspace}>
        <MemoryRouter>{node}</MemoryRouter>
      </WorkspaceContext.Provider>
    </QueryClientProvider>,
  );
}

describe("market preview", () => {
  it("says the counts come from workspace data", async () => {
    show(<MarketPreview icp={{ id: "i1", current_version: 1, personas: [] } as unknown as IcpDetailData} />);
    expect(await screen.findByText(/already in this workspace/)).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Finance lead" })).toBeInTheDocument();
  });
});

describe("analytics", () => {
  it("does not call a small A/B sample significant", async () => {
    show(<ExperimentsTab />);
    expect(await screen.findByText(/Not enough data yet/)).toBeInTheDocument();
    expect(screen.queryByText("Significant")).not.toBeInTheDocument();
  });

  it("shows no cost figure when the count is zero", async () => {
    show(<CostsTab />);
    expect(await screen.findByText("Sandbox prices are simulated.")).toBeInTheDocument();
    expect(screen.getAllByText("–")).toHaveLength(2);
  });
});

describe("deliverability", () => {
  it("never shows an unreachable blocklist as not listed, and checks on request", async () => {
    show(<Blocklist id="d1" domain="send.example" checkedAt={null}
      state={{ status: "unknown", results: [{ zone: "dbl.spamhaus.org", target: "send.example", status: "unknown" }] }} />);
    expect(screen.queryByText("Not listed")).not.toBeInTheDocument();
    expect(screen.getByText(/No usable answer from dbl.spamhaus.org/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Check blocklists for send.example" }));
    await vi.waitFor(() => expect(sent[0]?.url).toContain("/domains/d1/blocklist-check"));
  });

  it("projects the ramp", async () => {
    show(<RampPanel mailboxes={[{ id: "m1", email: "a@send.example" }]} />);
    expect(await screen.findByText(/reached on day 5/)).toBeInTheDocument();
  });
});

describe("global suppression", () => {
  it("does not let staff remove a complaint", async () => {
    show(<Suppressions />);
    expect(await screen.findByRole("button", { name: "Remove gone@example.org" })).toHaveAttribute("aria-disabled", "true");
  });
});

describe("automations", () => {
  it("describes a rule in words and turns it off", async () => {
    show(<Automations />);
    expect(await screen.findByText("When a lead is added, mark the lead contacted.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Turn off Follow up" }));
    await vi.waitFor(() => expect(sent[0]?.body).toEqual({ enabled: false }));
  });
});
