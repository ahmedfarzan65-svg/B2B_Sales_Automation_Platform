import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceContext, type Workspace } from "@/auth/workspace";
import { resetCsrf } from "@/lib/api";
import { createQueryClient } from "@/lib/queryClient";
import { Composer } from "../inbox/ThreadPane";
import CampaignWizard from "./CampaignWizard";
import ReviewPage from "./ReviewPage";
import { SequenceEditor } from "./SequencePage";
import type { CampaignDetail } from "./types";

const ws = {
  id: "w1", name: "QA", timezone: "UTC", default_send_window: { days: [0], start: "09:00", end: "17:00" },
  current_user_role: "owner", permissions: ["campaigns.write", "campaigns.send", "inbox.write"],
} as unknown as Workspace;

const campaign: CampaignDetail = {
  id: "c1", name: "Spring", status: "draft", icp_version: null, audience_list: "l1", mailbox_ids: ["m1"],
  send_window: { days: [0], start: "09:00", end: "17:00" }, timezone: "UTC", track_opens: false, track_clicks: false,
  cooldown_days: 30, start_at: null, pause_reason: "", created_at: "2026-01-01T00:00:00Z", sequence_version: 1, enrollment_counts: {},
  graph: {
    nodes: [
      { id: "start", type: "start", data: {} },
      { id: "n1", type: "email", data: { subject: "Hi", body: "Hello" } },
      { id: "end", type: "end", data: {} },
    ],
    edges: [{ id: "e0", source: "start", target: "n1" }, { id: "e1", source: "n1", target: "end" }],
  },
};

const calls: { method: string; url: string; body: Record<string, unknown> | null }[] = [];
const dry = {
  valid: true, errors: [], warnings: [], eligible_count: 2, blocked_count: 1, blocked_reasons: { no_email: 1 },
  samples: [{ lead_id: "a", email: "ada@acme.test", eligible: true, reason: null, subject: "Hi Ada", body: "Hello Ada" }],
  sending_days: 1, first_send_at: null, last_first_touch_at: null,
};
const respond = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(status < 400 ? { data, meta: { page: 1, pages: 1, total: 1, page_size: 50 } } : data), { status }));

beforeEach(() => {
  resetCsrf();
  calls.length = 0;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url.endsWith("/auth/csrf")) return respond({ csrf_token: "t" });
    calls.push({ method, url, body: typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : null });
    if (url.endsWith("/dry-run")) return respond(dry);
    if (url.endsWith("/schedule")) return respond({ eligible_count: 2 }, 202);
    if (url.endsWith("/validate")) return respond({ valid: false, errors: ["Email step n1 needs a message."], warnings: [] });
    if (url.endsWith("/reply")) return respond({ error: { code: "x", message: "Mailbox is paused." } }, 422);
    if (url.includes("/lists")) return respond([{ id: "l1", name: "QA list", lead_count: 3, list_type: "static", flagged_purchased: false }]);
    if (url.endsWith("/campaigns") && method === "POST") return respond({ ...campaign, id: "c1" }, 201);
    if (url.includes("/mailboxes")) return respond([{ id: "m1", email: "s@acme.test", status: "active", provider: "sandbox" }]);
    if (url.includes("/canned-replies") || url.includes("/templates")) return respond([]);
    if (url.endsWith("/members")) return respond({ members: [] });
    if (url.endsWith("/campaigns/c1")) return respond(campaign);
    return respond({});
  }));
});

function mount(ui: React.ReactNode, path = "/", route = "*") {
  const client = createQueryClient();
  client.setQueryData(["me"], { id: "u1", email: "me@acme.test" });
  return render(
    <QueryClientProvider client={client}>
        <WorkspaceContext.Provider value={ws}>
          <MemoryRouter initialEntries={[path]}><Routes><Route path={route} element={ui} /></Routes></MemoryRouter>
        </WorkspaceContext.Provider>
    </QueryClientProvider>,
  );
}

describe("outreach flows", () => {
  it("schedules only after a dry run and an explicit confirmation", async () => {
    mount(<ReviewPage />, "/c/c1", "/c/:campaignId");
    const schedule = await screen.findByRole("button", { name: "Schedule campaign" });
    expect(schedule).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(screen.getByRole("button", { name: "Run dry run" }));
    expect(await screen.findByText("Hello Ada")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Schedule campaign" }));
    expect(calls.some((c) => c.url.endsWith("/schedule"))).toBe(false);
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Schedule campaign" }));
    await vi.waitFor(() => expect(calls.some((c) => c.url.endsWith("/schedule"))).toBe(true));
  });

  it("builds a sequence from the keyboard-accessible step list and shows server problems on the step", async () => {
    mount(<SequenceEditor campaign={campaign} />);
    await userEvent.click(screen.getByRole("button", { name: "Step list" }));
    const list = screen.getByRole("list", { name: "Sequence steps" });
    await userEvent.click(within(list).getByRole("button", { name: /Email n1/ }));
    await userEvent.click(screen.getByRole("button", { name: "Add step after" }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "Wait" }));
    await userEvent.click(screen.getByRole("button", { name: "Save and check" }));
    expect(await within(list).findByText("Email step n1 needs a message.")).toBeInTheDocument();
    const patch = calls.find((c) => c.method === "PATCH")!;
    const graph = patch.body!.graph as CampaignDetail["graph"];
    expect(graph.nodes.map((n) => n.type)).toContain("wait");
  });

  it("wizard saves a draft per stage and sends the message steps", async () => {
    mount(<CampaignWizard />);
    await userEvent.type(screen.getByLabelText("Campaign name"), "Autumn");
    await userEvent.selectOptions(await screen.findByLabelText("Lead list"), "l1");
    await userEvent.click(screen.getByRole("button", { name: "Save and continue" }));
    await userEvent.click(await screen.findByLabelText("s@acme.test"));
    await userEvent.click(screen.getByRole("button", { name: "Save and continue" }));
    await userEvent.type((await screen.findAllByLabelText("Subject"))[0]!, "Hello");
    for (const box of screen.getAllByLabelText("Message")) await userEvent.type(box, "A short note");
    await userEvent.click(screen.getByRole("button", { name: "Save and continue" }));
    await screen.findByText("Sending days");
    const patches = calls.filter((c) => c.method === "PATCH");
    expect(patches.at(-1)!.body!.steps).toHaveLength(3);
  });

  it("keeps the reply draft when sending fails and reuses its idempotency key", async () => {
    mount(<Composer threadId="t1" canReply onSent={() => {}} />);
    const box = screen.getByLabelText("Your reply");
    await userEvent.type(box, "Thanks");
    await userEvent.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByText("Mailbox is paused.")).toBeInTheDocument();
    expect(box).toHaveValue("Thanks");
    await userEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await vi.waitFor(() => expect(calls.filter((c) => c.url.endsWith("/reply"))).toHaveLength(2));
    const [a, b] = calls.filter((c) => c.url.endsWith("/reply"));
    expect(a!.body!.idempotency_key).toBe(b!.body!.idempotency_key);
  });
});
