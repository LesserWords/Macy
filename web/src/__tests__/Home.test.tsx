import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { AppShell } from "../components/AppShell";
import { Home } from "../pages/Home";

describe("AppShell capability & role navigation", () => {
  it("hides disabled capability tabs and hides Workspace Settings for editors/viewers", () => {
    render(
      <AppShell
        workspaceName="Acme Marketing"
        role="editor"
        enabledCapabilities={["core-compliance"]}
        activeTab="home"
        onSelectTab={() => {}}
      >
        <div>Body</div>
      </AppShell>,
    );
    expect(screen.getByText("Home")).toBeInTheDocument();
    expect(screen.queryByText("Content Ideas")).not.toBeInTheDocument();
    expect(screen.queryByText("Site & SEO Health")).not.toBeInTheDocument();
    expect(screen.queryByText("Workspace Settings")).not.toBeInTheDocument();
  });

  it("shows Workspace Settings for admins and renders enabled capability tabs", () => {
    render(
      <AppShell
        workspaceName="Acme Marketing"
        role="admin"
        enabledCapabilities={["core-compliance", "editorial-pipeline", "seo-audit"]}
        activeTab="home"
        onSelectTab={() => {}}
      >
        <Home
          pendingIdeasCount={3}
          pendingDraftsCount={2}
          monthlySpentUsd={12.5}
          monthlyCapUsd={50}
          onNavigate={() => {}}
        />
      </AppShell>,
    );
    expect(screen.getByText("Content Ideas")).toBeInTheDocument();
    expect(screen.getByText("Site & SEO Health")).toBeInTheDocument();
    expect(screen.getByText("Workspace Settings")).toBeInTheDocument();
    expect(screen.getByText(/12\.50/)).toBeInTheDocument();
    expect(screen.getByText(/50\.00/)).toBeInTheDocument();
  });
});

describe("Readiness checklist (M18-03 R2)", () => {
  it("shows what is missing before a run, links each step, and shows the per-run cap", () => {
    const onOpenSettings = vi.fn();
    const onStartRun = vi.fn();
    render(
      <Home
        pendingIdeasCount={0}
        pendingDraftsCount={0}
        monthlySpentUsd={0}
        monthlyCapUsd={25}
        onNavigate={() => {}}
        canStartRun
        onStartRun={onStartRun}
        readiness={{ sources: 0, brand: false, appsVerified: 1, appsTotal: 6, runCapUsd: 5 }}
        onOpenSettings={onOpenSettings}
      />,
    );
    const steps = within(screen.getByRole("list", { name: "Before your first run" })).getAllByRole("listitem");
    expect(steps.map((s) => s.textContent)).toEqual([
      expect.stringContaining("Add trusted sources"),
      expect.stringContaining("Set your brand voice"),
      expect.stringContaining("1 of 6 verified"),
      expect.stringContaining("Run now"),
    ]);
    expect(steps[0]).toHaveTextContent("Not done");
    fireEvent.click(within(steps[0]).getByRole("button", { name: "Add trusted sources" }));
    expect(onOpenSettings).toHaveBeenCalledWith("sources");
    expect(steps[3]).toHaveTextContent("Limit: US$ 5.00 per run");
    fireEvent.click(within(steps[3]).getByRole("button", { name: "Run now" }));
    expect(onStartRun).toHaveBeenCalled();
  });

  it("links to the cost limit when no campaign sets one", () => {
    const onOpenSettings = vi.fn();
    render(
      <Home
        pendingIdeasCount={0}
        pendingDraftsCount={0}
        monthlySpentUsd={0}
        monthlyCapUsd={25}
        onNavigate={() => {}}
        canStartRun
        onStartRun={() => {}}
        readiness={{ sources: 0, brand: false, appsVerified: 0, appsTotal: 0, runCapUsd: null }}
        onOpenSettings={onOpenSettings}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Set the cost limit per run" }));
    expect(onOpenSettings).toHaveBeenCalledWith("campaign");
  });

  it("marks finished steps as done", () => {
    render(
      <Home
        pendingIdeasCount={0}
        pendingDraftsCount={0}
        monthlySpentUsd={0}
        monthlyCapUsd={25}
        onNavigate={() => {}}
        canStartRun
        onStartRun={() => {}}
        readiness={{ sources: 3, brand: true, appsVerified: 6, appsTotal: 6, runCapUsd: 5 }}
        onOpenSettings={() => {}}
      />,
    );
    const steps = within(screen.getByRole("list", { name: "Before your first run" })).getAllByRole("listitem");
    expect(steps.slice(0, 3).every((s) => s.textContent?.includes("Done"))).toBe(true);
  });
});
