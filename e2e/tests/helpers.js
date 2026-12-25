import { expect } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const MAIL_DIR = process.env.E2E_MAIL_DIR ?? fileURLToPath(new URL("../../logs/mail/", import.meta.url));

export const runId = `${Date.now().toString(36)}${randomBytes(2).toString("hex")}`;
export const newPassword = () => `E2e-${randomBytes(12).toString("base64url")}-9z`;

const decodeQuotedPrintable = (s) =>
  s.replace(/=\r?\n/g, "").replace(/=([0-9A-F]{2})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));

/** The newest link of the given shape that the dev file mail backend wrote for this recipient. */
export async function mailedLink(recipient, pattern) {
  let link;
  await expect.poll(() => {
    for (const name of readdirSync(MAIL_DIR).sort().reverse()) {
      const raw = readFileSync(MAIL_DIR + "/" + name, "utf-8");
      // One file may hold several messages: the backend appends per connection.
      for (const message of raw.split(/^-{20,}\s*$/m).reverse()) {
        if (!message.includes(`To: ${recipient}`)) continue;
        const found = decodeQuotedPrintable(message).match(pattern);
        if (found) {
          link = new URL(found[0]);
          return true;
        }
      }
    }
    return false;
  }, { message: `mail with a link for ${recipient}` }).toBe(true);
  return link.pathname + link.search;
}

/**
 * Collects console errors and uncaught exceptions. The one allowance is the browser's own log line for the
 * signed-out session probe: GET /auth/me answers 401 by design before sign in.
 */
export function watchConsole(page, sink) {
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    const url = m.location().url ?? "";
    if (url.endsWith("/api/v1/auth/me") && m.text().includes("401")) return;
    sink.push(`${new URL(page.url()).pathname}: ${m.text()} ${url}`);
  });
  page.on("pageerror", (e) => sink.push(`${new URL(page.url()).pathname}: uncaught ${e.message}`));
}

export const heading = (page, name) => page.getByRole("heading", { level: 1, name });

export async function register(page, { name, email, password }) {
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(heading(page, "Check your email")).toBeVisible();
}

export async function verifyEmail(page, email) {
  await page.goto(await mailedLink(email, /https?:\/\/[^\s]+\/verify-email\?token=[\w-]+/));
  await expect(heading(page, "Email verified")).toBeVisible();
}

export async function signIn(page, { email, password }) {
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

/** Elements that make the document scroll sideways, for a useful failure message. */
export const horizontalOverflow = (page) => page.evaluate(() => {
  const width = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth <= width) return [];
  const wide = [...document.querySelectorAll("body *")]
    .filter((el) => el.getBoundingClientRect().right > width + 1)
    .slice(0, 5)
    .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 80)}`);
  return [`scrollWidth ${document.documentElement.scrollWidth} > ${width}`, ...wide];
});
