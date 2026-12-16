import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
    const nav = within(screen.getByRole("navigation"));
    expect(nav.getByText("Home")).toBeInTheDocument();
    expect(nav.queryByText("Ideas")).not.toBeInTheDocument();
    expect(nav.queryByText("SEO")).not.toBeInTheDocument();
    expect(nav.queryByText("Settings")).not.toBeInTheDocument();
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
    const nav = within(screen.getByRole("navigation"));
    expect(nav.getByText("Ideas")).toBeInTheDocument();
    expect(nav.getByText("SEO")).toBeInTheDocument();
    expect(nav.getByText("Settings")).toBeInTheDocument();
    expect(screen.getByText(/12\.50/)).toBeInTheDocument();
    expect(screen.getByText(/50\.00/)).toBeInTheDocument();
  });
});

describe("Short menu and language menu (M18-04 Y4, Y9)", () => {
  it("uses short labels and offers the languages in a menu", async () => {
    const { default: i18n } = await import("../i18n");
    await i18n.changeLanguage("pt-BR");
    const onChangeLocale = vi.fn();
    render(
      <AppShell
        workspaceName="Acme"
        role="admin"
        enabledCapabilities={["core-compliance", "editorial-pipeline", "seo-audit"]}
        activeTab="home"
        onSelectTab={() => {}}
        onChangeLocale={onChangeLocale}
      >
        <div />
      </AppShell>,
    );
    const nav = within(screen.getByRole("navigation"));
    for (const label of ["Início", "Ideias", "Rascunhos", "SEO", "Configurações"]) {
      expect(nav.getByRole("button", { name: label })).toBeInTheDocument();
    }
    const language = screen.getByRole("combobox", { name: "Idioma" });
    expect(within(language).getAllByRole("option").map((o) => o.textContent)).toEqual(["Português (BR)", "English (US)"]);
    fireEvent.change(language, { target: { value: "en-US" } });
    expect(onChangeLocale).toHaveBeenCalledWith("en-US");
    await i18n.changeLanguage("en-US");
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
        readiness={{ sources: 0, brand: false, appsVerified: 1, appsTotal: 6, runCapUsd: 5, published: 0 }}
        onOpenSettings={onOpenSettings}
      />,
    );
    const steps = within(screen.getByRole("list", { name: "Before your first run" })).getAllByRole("listitem");
    expect(steps.map((s) => s.textContent)).toEqual([
      expect.stringContaining("Add trusted sources"),
      expect.stringContaining("Set your brand voice"),
      expect.stringContaining("1 of 6 verified"),
      expect.stringContaining("Import your published posts"),
      expect.stringContaining("Run now"),
    ]);
    expect(steps[0]).toHaveTextContent("Not done");
    fireEvent.click(within(steps[0]).getByRole("button", { name: "Add trusted sources" }));
    expect(onOpenSettings).toHaveBeenCalledWith("sources");
    fireEvent.click(within(steps[3]).getByRole("button", { name: "Import your published posts" }));
    expect(onOpenSettings).toHaveBeenCalledWith("posts");
    expect(steps[4]).toHaveTextContent("Limit: US$ 5.00 per run");
    fireEvent.click(within(steps[4]).getByRole("button", { name: "Run now" }));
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
        readiness={{ sources: 0, brand: false, appsVerified: 0, appsTotal: 0, runCapUsd: null, published: 0 }}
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
        readiness={{ sources: 3, brand: true, appsVerified: 6, appsTotal: 6, runCapUsd: 5, published: 12 }}
        onOpenSettings={() => {}}
      />,
    );
    const steps = within(screen.getByRole("list", { name: "Before your first run" })).getAllByRole("listitem");
    expect(steps.slice(0, 4).every((s) => s.textContent?.includes("Done"))).toBe(true);
    expect(steps[3]).toHaveTextContent("12 published posts");
  });
});

describe("Home Gate 1 card", () => {
  it("brings the idea card back when its decision fails", async () => {
    const onDecideIdea = vi.fn().mockResolvedValue(false);
    render(
      <Home
        pendingIdeasCount={1}
        pendingDraftsCount={0}
        monthlySpentUsd={0}
        monthlyCapUsd={25}
        onNavigate={() => {}}
        ideas={[{ id: "idea-1", title: "Failing idea", primaryKeyword: "kw", score: 80, funnelStage: "mofu", angle: "a", runId: "run-1" }]}
        onDecideIdea={onDecideIdea}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(screen.getByText("Failing idea")).toBeInTheDocument());
  });
});
