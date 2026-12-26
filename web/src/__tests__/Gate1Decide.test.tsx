import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { App } from "../App";

const ws = { workspace_id: "ws-1", slug: "demo", name: "Demo" };
const idea = { id: "idea-1", title: "Gate one idea", primary_keyword: "kw", total: 80, run_id: "run-1" };

function reply(path: string): unknown {
  if (path.startsWith("/api/v1/auth/me")) return { user: { user_id: "u-1", email: "a@example.test" }, workspaces: [{ ...ws, role: "admin" }] };
  if (path.startsWith("/api/v1/home")) return { workspace: ws, status: {}, enabled_capabilities: ["editorial-pipeline"] };
  if (path.startsWith("/api/v1/capabilities"))
    return { available_capabilities: [{ slug: "editorial-pipeline", always_enabled: false }], enabled_capabilities: ["editorial-pipeline"] };
  if (path.startsWith("/api/v1/ideas?")) return { items: [idea] };
  if (path.startsWith("/api/v1/campaign")) return { campaign: null };
  if (path.startsWith("/api/v1/brand")) return { brand: null };
  return { items: [] };
}

function stubFetch(onDecide: () => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "POST" && path.includes("/decide")) return onDecide();
      return new Response(JSON.stringify(reply(path)), { status: 200 });
    }),
  );
}

const conflict = () =>
  new Response(JSON.stringify({ code: "CONFLICT", user_message: "Already decided" }), { status: 409 });

afterEach(() => vi.unstubAllGlobals());

describe("Gate 1 decide failure (App wiring)", () => {
  it("brings the Home card back and shows the error when decide returns 409", async () => {
    await i18n.changeLanguage("en-US");
    stubFetch(conflict);
    render(<App />);
    await screen.findByText("Gate one idea");
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already decided");
    await waitFor(() => expect(screen.getByText("Gate one idea")).toBeInTheDocument());
  });

  it("brings the Ideas card back when the network is down, and drops the error on tab change", async () => {
    await i18n.changeLanguage("en-US");
    let down = false;
    stubFetch(() => {
      down = true;
      throw new TypeError("network down");
    });
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (path: string, init?: RequestInit) => (down ? Promise.reject(new TypeError("network down")) : real(path, init)));
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /^Ideas/ }));
    await screen.findByText("Gate one idea");
    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("network down");
    await waitFor(() => expect(screen.getByText("Gate one idea")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Home" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
