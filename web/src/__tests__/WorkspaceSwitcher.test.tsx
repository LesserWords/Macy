import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import designMd from "../../DESIGN.md?raw";
import { AppShell, studioRole } from "../components/AppShell";
import i18n from "../i18n";
import { WORKSPACE_COLORS, workspaceColor } from "../lib/workspaceColor";

const workspaces = [
  { workspace_id: "ws-1", name: "Acme", color: "#a8204a" },
  { workspace_id: "ws-2", name: "Beta Shop", color: null },
];

const EXPECTED_PALETTE: ReadonlyArray<{ id: string; hex: string }> = [
  { id: "indigo", hex: "#3b4cb8" },
  { id: "teal", hex: "#0f766e" },
  { id: "forest", hex: "#2f6b2f" },
  { id: "ochre", hex: "#8a6100" },
  { id: "rust", hex: "#b4471f" },
  { id: "crimson", hex: "#a8204a" },
  { id: "violet", hex: "#6d3fc0" },
  { id: "slate", hex: "#475569" },
];

beforeEach(async () => {
  await i18n.changeLanguage("en-US");
});

describe("Workspace switcher, colours, and role default", () => {
  it("shows workspace tabs, marks the active one with --ws, and switches on click", () => {
    const onSwitchWorkspace = vi.fn();
    render(
      <AppShell
        workspaceName="Acme"
        role="editor"
        enabledCapabilities={["core-compliance"]}
        activeTab="home"
        onSelectTab={() => {}}
        workspaces={workspaces}
        activeWorkspaceId="ws-1"
        onSwitchWorkspace={onSwitchWorkspace}
      >
        <div>Body</div>
      </AppShell>,
    );
    const nav = screen.getByRole("navigation", { name: "Workspace" });
    const acme = within(nav).getByRole("button", { name: "Acme" });
    const beta = within(nav).getByRole("button", { name: "Beta Shop" });

    expect(acme.getAttribute("aria-current")).toBe("true");
    expect(beta.getAttribute("aria-current")).toBeNull();
    expect(acme.style.getPropertyValue("--ws").trim().toLowerCase()).toBe("#a8204a");
    expect(beta.style.getPropertyValue("--ws").trim().toLowerCase()).toBe("#0f766e");
    expect(screen.getByTestId("workspace-bar").style.getPropertyValue("--ws").trim().toLowerCase()).toBe(
      "#a8204a",
    );

    fireEvent.click(acme);
    expect(onSwitchWorkspace).not.toHaveBeenCalled();

    fireEvent.click(beta);
    expect(onSwitchWorkspace).toHaveBeenCalledWith("ws-2");
  });

  it("shows no workspace navigation or bar for a single workspace and keeps h1", () => {
    render(
      <AppShell
        workspaceName="Acme"
        role="admin"
        enabledCapabilities={["core-compliance"]}
        activeTab="home"
        onSelectTab={() => {}}
        workspaces={workspaces.slice(0, 1)}
        activeWorkspaceId="ws-1"
        onSwitchWorkspace={vi.fn()}
      >
        <div>Body</div>
      </AppShell>,
    );
    expect(screen.queryByRole("navigation", { name: "Workspace" })).toBeNull();
    expect(screen.queryByTestId("workspace-bar")).toBeNull();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Acme");
  });

  it("treats an unknown or missing role as viewer", () => {
    expect(studioRole("admin")).toBe("admin");
    expect(studioRole("editor")).toBe("editor");
    expect(studioRole("viewer")).toBe("viewer");
    expect(studioRole("superadmin")).toBe("viewer");
    expect(studioRole(undefined)).toBe("viewer");
  });

  it("returns explicit colour or a stable default from WORKSPACE_COLORS", () => {
    expect(workspaceColor({ workspace_id: "ws-1", color: "#0f766e" })).toBe("#0f766e");
    expect(WORKSPACE_COLORS).toHaveLength(8);
    const first = workspaceColor({ workspace_id: "ws-2", color: null });
    const second = workspaceColor({ workspace_id: "ws-2" });
    expect(WORKSPACE_COLORS.map((c) => c.hex)).toContain(first);
    expect(second).toBe(first);
    // Literal defaults: two neighbouring ids must not get the same colour.
    expect(first).toBe("#0f766e");
    expect(workspaceColor({ workspace_id: "ws-1" })).toBe("#3b4cb8");
  });

  it("matches WORKSPACE_COLORS hex values to web/DESIGN.md tokens", () => {
    expect(WORKSPACE_COLORS).toEqual(EXPECTED_PALETTE);
    for (const { id, hex } of EXPECTED_PALETTE) {
      const match = designMd.match(new RegExp(`^\\s*workspace-${id}:\\s*"(#[0-9a-fA-F]{6})"\\s*$`, "m"));
      expect(match, `missing workspace-${id} token in web/DESIGN.md`).not.toBeNull();
      expect(match?.[1].toLowerCase()).toBe(hex);
    }
  });
});
