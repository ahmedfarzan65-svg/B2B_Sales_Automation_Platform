import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceContext, type Workspace } from "@/auth/workspace";
import { resetCsrf } from "@/lib/api";
import { createQueryClient } from "@/lib/queryClient";
import { RunDialog } from "../enrichment/RunDialog";
import ImportWizard from "../import/ImportWizard";
import { checkFile } from "../import/model";
import { draftSchema, toAttributes, toDraft } from "../icps/model";
import { toDefinition, toValues } from "../lists/filter";
import { toCsv } from "./utils";

const reply = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status }));
let calls: { url: string; method: string; body: unknown }[] = [];
let routes: Record<string, unknown> = {};

beforeEach(() => {
  resetCsrf();
  calls = [];
  routes = {};
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/auth/csrf")) return reply({ data: { csrf_token: "t" } });
    const method = init?.method ?? "GET";
    const body = typeof init?.body === "string" ? JSON.parse(init.body) as unknown : init?.body;
    calls.push({ url, method, body });
    const key = Object.keys(routes).find((k) => url.includes(k));
    return reply({ data: key ? routes[key] : [], meta: { page: 1, page_size: 50, total: 0, pages: 1 } });
  }));
});

const ws = { id: "w1", permissions: ["leads.import", "enrichment.run"], current_user_role: "owner" } as unknown as Workspace;
const mount = (node: React.ReactNode) => render(
  <QueryClientProvider client={createQueryClient()}>
    <WorkspaceContext.Provider value={ws}><MemoryRouter>{node}</MemoryRouter></WorkspaceContext.Provider>
  </QueryClientProvider>,
);

describe("enrichment run", () => {
  it("spends nothing until the estimate is confirmed", async () => {
    routes = {
      "enrichment/providers": { fields: ["verified_email", "phone"] },
      "enrichment/estimate": {
        estimate_id: "e1", lead_count: 2, leads_needing_data: 2, estimated_cost: 0.06, max_cost: 0.3, cache_hits: 0,
        providers: [{ provider: "hunter-sandbox", sandbox: true, unit_cost: 0.02, hit_rate: 0.5 }],
        budget: { cap: 10, used: 0, reserved: 0, available: 10 }, note: "Not binding.",
      },
      "enrichment/runs": { run_id: "r1" },
    };
    mount(<RunDialog scope={{ lead_ids: ["a", "b"] }} open onOpenChange={() => {}} />);
    await screen.findByLabelText("Phone");
    await userEvent.click(screen.getByRole("button", { name: "Estimate cost" }));
    expect(await screen.findByText("Highest possible cost")).toBeInTheDocument();
    expect(screen.getByText("Sandbox")).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("enrichment/runs"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Start run" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("enrichment/runs"))?.body)
      .toEqual({ estimate_id: "e1", confirm: true }));
  });
});

describe("import wizard", () => {
  it("previews before committing and shows row errors", async () => {
    routes = {
      "import/preview": {
        preview_id: "p1", filename: "a.csv", headers: ["Email"], mapping: { Email: "email" }, targets: ["email"],
        total_rows: 2, valid_rows: 1, rejected_rows: 1, duplicate_rows: 0,
        errors: [{ row: 3, field: "email", reason: "invalid_format" }], sample: [],
      },
      "import/commit": {
        created_leads: 1, created_contacts: 1, created_companies: 0, updated: 0, skipped: 0, rejected_rows: 1,
        errors: [], conflicts: [], list_id: null,
      },
    };
    mount(<ImportWizard />);
    await userEvent.upload(screen.getByLabelText("File"), new File(["Email\na@b.co"], "a.csv", { type: "text/csv" }));
    await userEvent.click(screen.getByRole("button", { name: "Upload and preview" }));
    await userEvent.click(await screen.findByRole("button", { name: "Check rows" }));
    expect(await screen.findByText("Invalid format")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("commit"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Import 1 rows" }));
    expect(await screen.findByText("New leads")).toBeInTheDocument();
    expect(calls.find((c) => c.url.includes("commit"))?.body).toMatchObject({ preview_id: "p1", dedupe_mode: "merge_review" });
  });

  it("rejects the wrong file type and size", () => {
    expect(checkFile(undefined)).toBe("Choose a file.");
    expect(checkFile(new File(["x"], "a.pdf"))).toMatch(/csv/);
    expect(checkFile(new File([new Uint8Array(6 * 1024 * 1024)], "a.csv"))).toMatch(/5 MB/);
    expect(checkFile(new File(["x"], "a.xlsx"))).toBeUndefined();
  });
});

describe("form rules", () => {
  it("validates an ICP draft and drops empty attributes", () => {
    expect(draftSchema.safeParse(toDraft({})).success).toBe(false);
    expect(draftSchema.safeParse(toDraft({ employee_min: 500, employee_max: 10 })).success).toBe(false);
    expect(toAttributes(toDraft({ industries: ["Software"], employee_min: 10 }))).toEqual({ industries: ["Software"], employee_min: 10 });
  });
  it("round-trips a dynamic list filter", () => {
    const definition = { status: ["new"], min_score: 50, industry: ["Software", "Retail"] };
    expect(toDefinition(toValues(definition))).toEqual(definition);
  });
  it("neutralises spreadsheet formulas", () => {
    expect(toCsv([["=HYPERLINK(1)", "a\"b"]])).toBe("\"'=HYPERLINK(1)\",\"a\"\"b\"");
  });
});
