import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, buildUrl, resetCsrf, setUnauthorizedHandler, wsPath } from "./api";

const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
const csrf = (token = "t1") => json({ data: { csrf_token: token } });
const fetchMock = vi.fn<typeof fetch>();
const header = (call: number) => (fetchMock.mock.calls[call]![1]!.headers as Record<string, string>)["X-CSRFToken"];

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  resetCsrf();
  setUnauthorizedHandler(null);
});

describe("api client", () => {
  it("builds workspace URLs and drops empty params", () => {
    expect(buildUrl(wsPath("w1", "leads"), { page: 2, q: "", status: undefined })).toBe("/api/v1/workspaces/w1/leads?page=2");
  });

  it("unwraps the envelope and keeps meta on lists", async () => {
    fetchMock.mockResolvedValueOnce(json({ data: { id: 1 }, meta: {} }));
    await expect(api.get("/x")).resolves.toEqual({ id: 1 });
    fetchMock.mockResolvedValueOnce(json({ data: [1], meta: { total: 9 } }));
    await expect(api.list("/x")).resolves.toMatchObject({ data: [1], meta: { total: 9 } });
  });

  it("sends the CSRF token on writes only", async () => {
    fetchMock.mockResolvedValueOnce(csrf()).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await api.post("/auth/logout");
    expect(header(1)).toBe("t1");
  });

  it("refreshes a stale CSRF token once", async () => {
    fetchMock
      .mockResolvedValueOnce(csrf("old"))
      .mockResolvedValueOnce(new Response("<h1>CSRF verification failed</h1>", { status: 403 }))
      .mockResolvedValueOnce(csrf("new"))
      .mockResolvedValueOnce(json({ data: { ok: true } }));
    await expect(api.post("/x", {})).resolves.toEqual({ ok: true });
    expect(header(3)).toBe("new");
  });

  it("surfaces codes, field errors and retry hints", async () => {
    fetchMock.mockResolvedValueOnce(
      json({ error: { code: "rate_limited", message: "Slow down", fields: { email: ["Bad"] }, request_id: "r1" } }, 429, { "Retry-After": "30" }),
    );
    const error = (await api.get("/x").catch((e: unknown) => e)) as ApiError;
    expect(error).toMatchObject({ status: 429, code: "rate_limited", retryAfter: 30, requestId: "r1" });
    expect(error.fields.email).toEqual(["Bad"]);
  });

  it("reports session loss, but not failed sign-ins", async () => {
    const lost = vi.fn();
    setUnauthorizedHandler(lost);
    fetchMock.mockResolvedValueOnce(csrf()).mockResolvedValueOnce(json({ error: { code: "invalid_credentials" } }, 401));
    await expect(api.post("/auth/login", {})).rejects.toMatchObject({ code: "invalid_credentials" });
    expect(lost).not.toHaveBeenCalled();
    fetchMock.mockResolvedValueOnce(json({ error: { code: "authentication_required" } }, 401));
    await expect(api.get("/workspaces")).rejects.toBeInstanceOf(ApiError);
    expect(lost).toHaveBeenCalledOnce();
  });

  it("turns a network failure into a readable error", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("boom"));
    await expect(api.get("/x")).rejects.toMatchObject({ code: "network_error", status: 0 });
  });
});
