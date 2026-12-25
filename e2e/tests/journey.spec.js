/** Core journey end to end through the real UI (NFR-MNT-02). Email stays on the sandbox transport. */
import { expect, test } from "@playwright/test";

import {
  heading, horizontalOverflow, mailedLink, newPassword, register, runId, signIn, verifyEmail, watchConsole,
} from "./helpers.js";

test.describe.configure({ mode: "serial" });

const owner = { name: "Edie Owner", email: `owner-${runId}@e2e-${runId}.example`, password: newPassword() };
const teammate = { name: "Tam Mate", email: `mate-${runId}@e2e-${runId}.example`, password: newPassword() };
const mailbox = `outbound@send-${runId}.example`;
const listName = `Pilot ${runId}`;
const campaignName = `Intro ${runId}`;
const subject = `Quick question ${runId}`;
const dealName = `Pilot deal ${runId}`;
const contacts = ["Ana Alder", "Ben Birch", "Cy Cedar"].map((full, i) => {
  const [first, last] = full.split(" ");
  const domain = `${last.toLowerCase()}-${runId}.example`;
  return { first, last, full, domain, company: `${last} Labs ${runId}`, email: `${first.toLowerCase()}@${domain}`,
    title: i === 0 ? "Head of Sales" : "" };
});

let context;
let page;
let base = "";
const consoleErrors = [];

test.beforeAll(async ({ browser }) => {
  context = await browser.newContext();
  page = await context.newPage();
  watchConsole(page, consoleErrors);
});
test.afterAll(async () => { await context?.close(); });
test.afterEach(() => {
  // Soft, so one noisy screen does not hide the rest of the journey.
  expect.soft(consoleErrors.splice(0), "console errors on visited pages").toEqual([]);
});

test("register", async () => {
  await page.goto("/register");
  await register(page, owner);
});

test("verify email from the dev mail file", async () => {
  await verifyEmail(page, owner.email);
});

test("sign in", async () => {
  await page.getByRole("link", { name: "Go to sign in" }).click();
  await signIn(page, owner);
  await expect(heading(page, "Create your first workspace")).toBeVisible();
});

test("create workspace", async () => {
  await page.getByLabel("Company or workspace name").fill(`Acme ${runId}`);
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page.waitForURL(/\/app\/w\/[0-9a-f-]+\/overview/);
  base = new URL(page.url()).pathname.replace(/\/overview$/, "");
});

test("fill sender identity and sending window", async () => {
  await page.goto(`${base}/settings/workspace`);
  await page.getByRole("tab", { name: "Sending" }).click();
  // Open every day, all day, so the worker may send whenever this test runs.
  for (const day of ["Sat", "Sun"]) await page.getByRole("checkbox", { name: day }).check();
  await page.getByLabel("From", { exact: true }).fill("00:00");
  await page.getByLabel("Until", { exact: true }).fill("23:59");
  await page.getByLabel("Sender identity").fill("Edie Owner, Acme");
  await page.getByLabel("Postal address").fill("1 Example Street, Exampleton");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Settings saved").first()).toBeVisible();
  await page.reload();
  await page.getByRole("tab", { name: "Sending" }).click();
  await expect(page.getByLabel("Sender identity")).toHaveValue("Edie Owner, Acme");
});

test("invite a teammate who accepts", async ({ browser }) => {
  await page.goto(`${base}/settings/members`);
  await page.getByRole("button", { name: "Invite member" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Email").fill(teammate.email);
  await dialog.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText("Invitation sent").first()).toBeVisible();

  const invitePath = await mailedLink(teammate.email, /https?:\/\/[^\s]+\/invite\/[\w-]+/);
  const other = await browser.newContext();
  const guest = await other.newPage();
  watchConsole(guest, consoleErrors);
  try {
    await guest.goto(invitePath);
    await guest.getByRole("link", { name: "Create an account" }).click();
    await register(guest, teammate);
    await verifyEmail(guest, teammate.email);
    await guest.goto(invitePath);
    await guest.getByRole("link", { name: "Sign in to accept" }).click();
    await signIn(guest, teammate);
    await guest.getByRole("button", { name: "Accept invitation" }).click();
    await guest.waitForURL(`**${base}/overview`);
    await expect(guest.getByRole("heading", { level: 1 })).toBeVisible();
  } finally {
    await other.close();
  }
  await page.goto(`${base}/settings/members`);
  await expect(page.getByRole("cell", { name: teammate.email })).toBeVisible();
});

test("create and activate an ICP", async () => {
  await page.goto(`${base}/icps/new`);
  await page.getByLabel("Profile name").fill(`Sales leaders ${runId}`);
  await page.getByLabel("What you sell and to whom")
    .fill("We sell sales software to software companies with 20 to 200 employees. Buyers are heads of sales.");
  await page.getByRole("button", { name: "Draft the profile" }).click();
  await page.getByRole("button", { name: "Save version" }).click({ timeout: 120_000 });
  await page.waitForURL(/\/icps\/[0-9a-f-]{36}$/);
  await page.getByRole("button", { name: "Activate" }).click();
  await expect(page.getByRole("button", { name: "Archive" })).toBeVisible();
});

test("import a CSV of synthetic contacts", async () => {
  const csv = ["first_name,last_name,email,company_name,company_domain,job_title",
    ...contacts.map((c) => [c.first, c.last, c.email, c.company, c.domain, c.title].join(","))].join("\n");
  await page.goto(`${base}/import`);
  await page.getByLabel("File", { exact: true })
    .setInputFiles({ name: "contacts.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await page.getByRole("button", { name: "Upload and preview" }).click();
  await page.getByRole("button", { name: "Check rows" }).click();
  await page.getByLabel("Add to list (optional)").fill(listName);
  await page.getByRole("button", { name: `Import ${contacts.length} rows` }).click();
  await page.getByRole("link", { name: "View list" }).click();
  for (const c of contacts) await expect(page.getByText(c.full).first()).toBeVisible();
});

test("enrich the imported list", async () => {
  await page.goto(`${base}/enrichment`);
  await page.getByRole("combobox", { name: "List", exact: true }).selectOption({ label: listName });
  await page.getByRole("button", { name: "Enrich whole list" }).click();
  await page.getByRole("dialog").getByRole("checkbox", { name: /job title/i }).check();
  await page.getByRole("button", { name: "Estimate cost" }).click();
  await page.getByRole("button", { name: "Start run" }).click();
  await page.waitForURL(/\/enrichment\/runs\/[0-9a-f-]+/);
  await expect(page.getByText(/^(Completed|Partial)$/).first()).toBeVisible({ timeout: 120_000 });
});

test("connect a sandbox mailbox", async () => {
  await page.goto(`${base}/settings/mailboxes`);
  await page.getByRole("button", { name: "Connect mailbox" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("tab", { name: "Sandbox" }).click();
  await dialog.getByLabel("Email address").fill(mailbox);
  await dialog.getByLabel("Sender name").fill("Edie Owner");
  await dialog.getByRole("button", { name: "Create sandbox mailbox" }).click();
  const row = page.getByRole("row", { name: new RegExp(mailbox) });
  await expect(row).toContainText("Sandbox");
  await expect(row).toContainText("Active");
});

test("build a campaign and schedule it", async () => {
  await page.goto(`${base}/campaigns/new`);
  const next = page.getByRole("button", { name: "Save and continue" });
  await page.getByLabel("Campaign name").fill(campaignName);
  await page.getByLabel("Lead list").selectOption({ label: `${listName} (${contacts.length})` });
  await next.click();
  await page.getByRole("checkbox", { name: mailbox }).check();
  await next.click();
  await page.getByRole("button", { name: "Remove step 3" }).click();
  await page.getByRole("button", { name: "Remove step 2" }).click();
  await page.getByLabel("Subject").fill(subject);
  await page.getByLabel("Message", { exact: true }).fill("Hi {{first_name|there}},\n\nWorth a short call?\n\nEdie");
  await next.click();
  await page.getByRole("button", { name: "Save and review" }).click();
  await page.getByRole("button", { name: "Run dry run" }).click();
  await expect(page.getByText("Settings and sequence are valid.")).toBeVisible();
  await page.getByRole("button", { name: "Schedule campaign" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Schedule campaign" }).click();
  await page.waitForURL(/\/campaigns\/[0-9a-f-]{36}$/);
  await expect(page.getByText("Running").first()).toBeVisible();
});

test("worker sends through the sandbox transport", async () => {
  // Pacing and jitter can hold the first message back for several minutes.
  await page.getByRole("tab", { name: "Messages" }).click();
  await expect(async () => {
    await page.reload();
    await page.getByRole("tab", { name: "Messages" }).click();
    await expect(page.getByRole("cell", { name: "Sent", exact: true }).first()).toBeVisible({ timeout: 5_000 });
  }).toPass({ timeout: 10 * 60_000, intervals: [10_000] });
  await expect(page.getByRole("cell", { name: mailbox }).first()).toBeVisible();
});

test("simulate a reply with the dev tool", async () => {
  await page.getByRole("button", { name: "Simulate (dev)" }).first().click();
  await page.getByRole("menuitem", { name: "Reply…" }).click();
  await page.getByLabel("Reply text").fill(`Yes, I am interested. Can we talk next week? ${runId}`);
  await page.getByRole("button", { name: "Simulate reply" }).click();
  await expect(page.getByText("Event simulated").first()).toBeVisible();
});

test("see the reply in the inbox", async () => {
  await page.goto(`${base}/inbox`);
  await page.getByRole("link", { name: new RegExp(`Re: ${subject}`) }).click();
  await expect(page.getByRole("list", { name: "Messages" })).toContainText(runId);
  await expect(page.getByRole("list", { name: "Messages" })).toContainText("Can we talk next week?");
});

test("create a deal and move it on the pipeline", async () => {
  const c = contacts[0];
  await page.goto(`${base}/pipeline`);
  await page.getByRole("button", { name: "New deal" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Deal name").fill(dealName);
  await dialog.getByLabel("Company").fill(c.company);
  await dialog.getByRole("button", { name: new RegExp(`^${c.company}`) }).click();
  await dialog.getByLabel("Contacts").fill(c.email);
  await dialog.getByRole("button", { name: new RegExp(c.full) }).first().click();
  await dialog.getByLabel("Value").fill("5000");
  await dialog.getByRole("button", { name: "Create deal" }).click();
  await page.waitForURL(/\/pipeline\/deals\/[0-9a-f-]+/);
  await expect(heading(page, dealName)).toBeVisible();

  await page.goto(`${base}/pipeline`);
  const stages = page.getByRole("region", { name: "Pipeline board" }).locator("section");
  await expect(stages.nth(0)).toContainText(dealName);
  const target = await stages.nth(1).getByRole("heading").innerText();
  await page.getByRole("button", { name: `Move ${dealName}` }).click();
  const moved = page.waitForResponse((r) => r.url().includes("/deals/") && r.request().method() !== "GET");
  await page.getByRole("menuitem", { name: target, exact: true }).click();
  expect((await moved).ok()).toBe(true);
  await page.reload();
  await expect(stages.nth(1)).toContainText(dealName);
});

test("open analytics", async () => {
  await page.goto(`${base}/analytics`);
  await expect(heading(page, "Analytics")).toBeVisible();
  await expect(page.getByRole("table", { name: "Campaign results" })).toContainText(campaignName);
  for (const tab of ["Funnel", "Breakdowns"]) {
    await page.getByRole("tab", { name: tab }).click();
    await expect(page.getByRole("tabpanel")).not.toBeEmpty();
    await page.waitForLoadState("networkidle");
  }
  await page.goto(`${base}/overview`);
  await page.waitForLoadState("networkidle");
});

for (const [width, height] of [[1280, 720], [1440, 900]]) {
  test(`main views have no horizontal overflow at ${width}px`, async () => {
    await page.setViewportSize({ width, height });
    for (const path of ["overview", "companies", "contacts", "leads", "campaigns", "inbox", "pipeline", "analytics",
      "settings/channels"]) {
      await page.goto(`${base}/${path}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect.soft(await horizontalOverflow(page), `horizontal overflow on ${path}`).toEqual([]);
    }
  });
}

test("key pages have no horizontal overflow at 375px", async () => {
  await page.setViewportSize({ width: 375, height: 812 });
  const paths = ["overview", "icps", "companies", "contacts", "leads", "lists", "import", "enrichment", "campaigns",
    "inbox", "pipeline", "tasks", "analytics", "settings/mailboxes", "settings/workspace", "settings/members", "settings/channels"];
  const check = async (path) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect.soft(await horizontalOverflow(page), `horizontal overflow on ${path}`).toEqual([]);
  };
  for (const p of paths) await check(`${base}/${p}`);
  await context.clearCookies();
  for (const p of ["/login", "/register", "/forgot-password"]) await check(p);
});
