import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
