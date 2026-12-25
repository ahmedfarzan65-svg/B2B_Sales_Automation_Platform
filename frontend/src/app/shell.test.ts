import { describe, expect, it } from "vitest";

import { safeNext } from "./paths";
import { navSections, routes, scoped } from "./registry";

describe("route registry", () => {
  it("collects feature routes with unique paths per scope", () => {
    const keys = routes.map((r) => `${r.scope ?? "workspace"}:${r.path}`);
    expect(new Set(keys).size).toBe(keys.length);
    expect(scoped("public").map((r) => r.path)).toContain("login");
  });

  it("orders navigation by blueprint group, overview first", () => {
    const [first] = navSections();
    expect(first?.group).toBe("Workspace");
    expect(first?.items[0]?.path).toBe("overview");
  });

  it("lazy loads every screen", async () => {
    for (const r of routes) await expect(r.load()).resolves.toHaveProperty("default");
  }, 60_000);
});

describe("safeNext", () => {
  it.each(["https://evil.test", "//evil.test", "/\\evil.test", "javascript:alert(1)", null])("rejects %s", (next) => {
    expect(safeNext(next)).toBe("/app");
  });
  it("keeps relative paths", () => expect(safeNext("/invite/abc")).toBe("/invite/abc"));
});
