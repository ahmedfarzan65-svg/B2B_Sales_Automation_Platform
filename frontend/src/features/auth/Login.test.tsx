import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { resetCsrf } from "@/lib/api";
import { createQueryClient } from "@/lib/queryClient";
import Login from "./Login";

const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }));
const sent: { otp: string }[] = [];

beforeEach(() => {
  resetCsrf();
  sent.length = 0;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url.endsWith("/auth/me")) return reply({ error: { code: "authentication_required" } }, 401);
    if (url.endsWith("/auth/csrf")) return reply({ data: { csrf_token: "t" } });
    sent.push(JSON.parse(String(init?.body)) as { otp: string });
    return reply({ error: { code: "otp_required", message: "Enter the code from your authenticator app." } }, 401);
  }));
});

describe("Login", () => {
  it("validates, then asks for the one-time code", async () => {
    render(
      <QueryClientProvider client={createQueryClient()}>
        <MemoryRouter><Login /></MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await userEvent.type(await screen.findByLabelText("Authenticator code"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Verify and sign in" }));
    await vi.waitFor(() => expect(sent.at(-1)?.otp).toBe("123456"));
  });
});
