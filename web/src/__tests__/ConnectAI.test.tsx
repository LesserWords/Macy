import { App } from "../App";
import i18n from "../i18n";
import { down, json, stubApp } from "../test/appStub";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ConnectAIDrawer } from "../components/ConnectAIDrawer";

describe("ConnectAIDrawer", () => {
  it("shows only the local stdio command in solo mode", () => {
    render(
      <ConnectAIDrawer enabledCapabilities={["core-compliance"]} mcpUrl="https://studio.example.com/mcp" workspaceSlug="acme" onCreateToken={vi.fn()} tokens={[]} onRevokeToken={vi.fn()} onClose={vi.fn()} />,
    );
    expect(screen.getByText("macy mcp --transport stdio")).toBeInTheDocument();
    expect(screen.queryByText("https://studio.example.com/mcp")).toBeNull();
  });

  it("gives remote clients the URL, a personal token, and starter prompts", async () => {
    const onCreateToken = vi.fn().mockResolvedValue("macy_pat_secret123");
    render(
      <ConnectAIDrawer enabledCapabilities={["remote-mcp"]} mcpUrl="https://studio.example.com/mcp" workspaceSlug="acme" onCreateToken={onCreateToken} tokens={[]} onRevokeToken={vi.fn()} onClose={vi.fn()} />,
    );
    expect(screen.getByText("https://studio.example.com/mcp")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create personal token" }));
    expect(onCreateToken).toHaveBeenCalledWith("Cursor / Antigravity");
    expect(await screen.findByText("macy_pat_secret123")).toBeInTheDocument();
    expect(screen.getByText(/"serverUrl": "https:\/\/studio.example.com\/mcp"/)).toBeInTheDocument();
    expect(screen.getByText(/^Audit https:\/\/example\.com in workspace 'acme'/)).toBeInTheDocument();
  });

  it("falls back to stdio with a note when remote-mcp has no public address", () => {
    render(
      <ConnectAIDrawer enabledCapabilities={["remote-mcp"]} mcpUrl={null} workspaceSlug="acme" onCreateToken={vi.fn()} tokens={[]} onRevokeToken={vi.fn()} onClose={vi.fn()} />,
    );
    expect(screen.getByText("macy mcp --transport stdio")).toBeInTheDocument();
    expect(screen.getByText(/no public address/i)).toBeInTheDocument();
  });

  it("lists active personal tokens and revokes one", () => {
    const onRevokeToken = vi.fn();
    const tokens = [
      { id: "t-1", name: "Cursor", token_prefix: "macy_pat_ab", last_used_at: null, revoked_at: null },
      { id: "t-2", name: "Old laptop", token_prefix: "macy_pat_cd", last_used_at: null, revoked_at: "2026-12-01T00:00:00Z" },
    ];
    render(
      <ConnectAIDrawer enabledCapabilities={["remote-mcp"]} mcpUrl="https://studio.example.com/mcp" workspaceSlug="acme" onCreateToken={vi.fn()} tokens={tokens} onRevokeToken={onRevokeToken} onClose={vi.fn()} />,
    );
    const list = screen.getByRole("list", { name: "Your personal tokens" });
    expect(list).toHaveTextContent("Cursor");
    expect(list).not.toHaveTextContent("Old laptop");
    fireEvent.click(screen.getByRole("button", { name: "Revoke Cursor" }));
    expect(onRevokeToken).toHaveBeenCalledWith("t-1");
  });
});

describe("Connect AI as a modal (M18-04 Y1-Y3)", () => {
  const props = {
    enabledCapabilities: ["remote-mcp"],
    workspaceSlug: "acme",
    onCreateToken: vi.fn(),
    tokens: [],
    onRevokeToken: vi.fn(),
  };

  it("opens as a dialog with focus inside and closes on Escape and on an outside click", () => {
    const onClose = vi.fn();
    render(<ConnectAIDrawer {...props} mcpUrl={`${window.location.origin}/mcp`} onClose={onClose} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog.tagName).toBe("DIALOG");
    expect(dialog.contains(document.activeElement)).toBe(true);
    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText(`${window.location.origin}/mcp`));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(dialog);
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("warns when the MCP address is on another origin and on localhost", () => {
    render(<ConnectAIDrawer {...props} mcpUrl="https://localhost/mcp" onClose={vi.fn()} />);
    const alert = screen.getByRole("note");
    expect(alert).toHaveTextContent(`Studio runs at ${window.location.origin}`);
    expect(alert).toHaveTextContent("https://localhost");
    expect(alert).toHaveTextContent(/cloud AI services .* cannot reach localhost/i);
  });

  it("does not warn about localhost for a public MCP address", () => {
    render(<ConnectAIDrawer {...props} mcpUrl="https://studio.example.com/mcp" onClose={vi.fn()} />);
    expect(screen.getByRole("note")).not.toHaveTextContent(/cannot reach localhost/i);
  });
});

describe("Personal tokens report the action, not the list reload (#339)", () => {
  const token = { id: "t-1", name: "Cursor", token_prefix: "macy_pat_ab", last_used_at: null, revoked_at: null };

  async function openDrawer(on: Parameters<typeof stubApp>[0]) {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/conectar-ia");
    stubApp({ caps: ["remote-mcp"], ...on });
    render(<App />);
    await screen.findByRole("button", { name: "Create personal token" });
  }
  const mcp = (path: string) => (path.startsWith("/api/v1/mcp/connect") ? json({ mcp_url: "https://s.example.com/mcp" }) : undefined);

  it("shows the new token when the list reload fails", async () => {
    let created = false;
    const shownOnce = ["macy", "pat", "new"].join("_");
    await openDrawer({
      on: (path, init) => {
        if (path === "/api/v1/mcp/tokens" && init?.method === "POST") {
          created = true;
          return json({ token: { token: shownOnce } });
        }
        if (created && path.startsWith("/api/v1/mcp/tokens?")) return down();
        return mcp(path);
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create personal token" }));

    expect(await screen.findByText(shownOnce)).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("The token list did not reload.");
    created = false;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
    vi.unstubAllGlobals();
  });

  it("says that a revoke failed", async () => {
    await openDrawer({
      on: (path, init) => {
        if (init?.method === "DELETE") return json({ code: "NOPE", user_message: "Not allowed" }, 403);
        if (path.startsWith("/api/v1/mcp/tokens?")) return json({ items: [token] });
        return mcp(path);
      },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Revoke Cursor" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Could not revoke the token: Not allowed");
    vi.unstubAllGlobals();
  });
});
