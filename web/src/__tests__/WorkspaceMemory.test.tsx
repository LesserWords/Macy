import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import i18n from "../i18n";
import { LAST_WORKSPACE_KEY } from "../lib/workspaceColor";

const WORKSPACES = [
  { workspace_id: "ws-1", slug: "acme", name: "Acme", role: "admin", color: "#a8204a" },
  { workspace_id: "ws-2", slug: "beta-shop", name: "Beta Shop", role: "admin", color: null },
];

function reply(path: string): unknown {
  if (path.startsWith("/api/v1/auth/me")) {
    return { user: { user_id: "u-1", email: "admin@example.test" }, workspaces: WORKSPACES };
  }
  if (path.startsWith("/api/v1/home")) {
    const id = new URL(path, "http://local").searchParams.get("workspace_id");
    const ws = WORKSPACES.find((w) => w.workspace_id === id) ?? WORKSPACES[0];
    return { workspace: ws, status: {}, enabled_capabilities: ["core-compliance", "editorial-pipeline"] };
  }
  if (path.startsWith("/api/v1/auth/providers")) return { google: false };
  if (path.startsWith("/api/v1/mcp/connect")) return { mcp_url: null };
  if (path.startsWith("/api/v1/campaign")) return { campaign: null };
  if (path.startsWith("/api/v1/brand")) return { brand: null };
  if (path.startsWith("/api/v1/integrations")) return { items: [], ports: [], presets: [] };
  if (path.startsWith("/api/v1/publications")) return { items: [], total: 0 };
  return { items: [] };
}

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Workspace memory and switch isolation", () => {
  it("opens the remembered workspace and skips requesting /home for the first one", async () => {
    localStorage.setItem(LAST_WORKSPACE_KEY, "ws-2");
    const paths: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        paths.push(path);
        return new Response(JSON.stringify(reply(path)), { status: 200 });
      }),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    const beta = within(nav).getByRole("button", { name: "Beta Shop" });
    await waitFor(() => expect(beta.getAttribute("aria-current")).toBe("true"));
    expect(paths.some((p) => p.includes("/api/v1/home?workspace_id=ws-2"))).toBe(true);
    expect(paths.some((p) => p.includes("/api/v1/home?workspace_id=ws-1"))).toBe(false);
  });

  it("falls back to the first workspace when the remembered id is no longer accessible", async () => {
    localStorage.setItem(LAST_WORKSPACE_KEY, "ws-gone");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => new Response(JSON.stringify(reply(path)), { status: 200 })),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    const acme = within(nav).getByRole("button", { name: "Acme" });
    await waitFor(() => expect(acme.getAttribute("aria-current")).toBe("true"));
    expect(screen.getByTestId("workspace-bar").style.getPropertyValue("--ws").trim().toLowerCase()).toBe("#a8204a");
  });

  it("stores the chosen workspace id when switching", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => new Response(JSON.stringify(reply(path)), { status: 200 })),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    fireEvent.click(within(nav).getByRole("button", { name: "Beta Shop" }));
    await waitFor(() => expect(localStorage.getItem(LAST_WORKSPACE_KEY)).toBe("ws-2"));
  });

  it("drops a late drafts response from the previous workspace", async () => {
    let resolveWs1Drafts: ((res: Response) => void) | null = null;
    vi.stubGlobal(
      "fetch",
      vi.fn((path: string) => {
        if (path === "/api/v1/drafts?workspace_id=ws-1") {
          return new Promise<Response>((resolve) => {
            resolveWs1Drafts = resolve;
          });
        }
        return Promise.resolve(new Response(JSON.stringify(reply(path)), { status: 200 }));
      }),
    );

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Workspace" });
    await waitFor(() => expect(resolveWs1Drafts).not.toBeNull());

    fireEvent.click(within(nav).getByRole("button", { name: "Beta Shop" }));
    const beta = within(nav).getByRole("button", { name: "Beta Shop" });
    await waitFor(() => expect(beta.getAttribute("aria-current")).toBe("true"));

    resolveWs1Drafts!(
      new Response(
        JSON.stringify({
          items: [{ id: "d-1", status: "pass", payload: { title: "Acme draft" } }],
        }),
        { status: 200 },
      ),
    );
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.queryByText("Acme draft")).toBeNull();
  });
});
