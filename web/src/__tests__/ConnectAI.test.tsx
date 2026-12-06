import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ConnectAIDrawer } from "../components/ConnectAIDrawer";

describe("ConnectAIDrawer", () => {
  it("shows only the local stdio command in solo mode", () => {
    render(
      <ConnectAIDrawer enabledCapabilities={["core-compliance"]} mcpUrl="https://studio.example.com/mcp" workspaceSlug="acme" onCreateToken={vi.fn()} onClose={vi.fn()} />,
    );
    expect(screen.getByText("macy mcp --transport stdio")).toBeInTheDocument();
    expect(screen.queryByText("https://studio.example.com/mcp")).toBeNull();
  });

  it("gives remote clients the URL, a personal token, and starter prompts", async () => {
    const onCreateToken = vi.fn().mockResolvedValue("macy_pat_secret123");
    render(
      <ConnectAIDrawer enabledCapabilities={["remote-mcp"]} mcpUrl="https://studio.example.com/mcp" workspaceSlug="acme" onCreateToken={onCreateToken} onClose={vi.fn()} />,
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
      <ConnectAIDrawer enabledCapabilities={["remote-mcp"]} mcpUrl={null} workspaceSlug="acme" onCreateToken={vi.fn()} onClose={vi.fn()} />,
    );
    expect(screen.getByText("macy mcp --transport stdio")).toBeInTheDocument();
    expect(screen.getByText(/no public address/i)).toBeInTheDocument();
  });
});
