import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { AppShell, studioRole } from "../components/AppShell";

const workspaces = [
  { workspace_id: "ws-1", name: "Acme" },
  { workspace_id: "ws-2", name: "Beta Shop" },
];

describe("Workspace switcher and role default", () => {
  it("lets a member of two workspaces switch", () => {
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
    fireEvent.change(screen.getByLabelText("Workspace"), { target: { value: "ws-2" } });
    expect(onSwitchWorkspace).toHaveBeenCalledWith("ws-2");
  });

  it("shows no switcher for a single workspace", () => {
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
    expect(screen.queryByLabelText("Workspace")).toBeNull();
  });

  it("treats an unknown or missing role as viewer", () => {
    expect(studioRole("admin")).toBe("admin");
    expect(studioRole("editor")).toBe("editor");
    expect(studioRole("viewer")).toBe("viewer");
    expect(studioRole("superadmin")).toBe("viewer");
    expect(studioRole(undefined)).toBe("viewer");
  });
});
