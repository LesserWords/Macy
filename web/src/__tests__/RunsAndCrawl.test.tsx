import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { AppShell } from "../components/AppShell";
import { Runs } from "../pages/Runs";
import { SeoHealth, type SiteReport } from "../pages/SeoHealth";

const RUN = {
  id: "0193a1b2-run",
  trigger: "manual",
  status: "queued",
  stage: "research",
  cost_usd: "0.40",
  created_at: "2026-12-07T10:00:00Z",
};

const SITE: SiteReport = {
  start_url: "https://example.com/",
  pages_crawled: 20,
  max_pages: 20,
  overall_score: 81,
  grade: "B",
  pages: [{ url: "https://example.com/", overall_score: 90 }],
  broken_internal_links: [{ url: "https://example.com/gone" }],
  duplicate_titles: { Home: ["https://example.com/", "https://example.com/a"] },
  orphan_pages: [],
};

describe("Runs screen", () => {
  it("shows run history and starts a run", () => {
    const onStart = vi.fn();
    render(<Runs runs={[RUN]} canStart busy={false} error={null} onStart={onStart} />);
    const table = screen.getByRole("table", { name: "Run history" });
    expect(table).toHaveTextContent("Queued");
    expect(table).toHaveTextContent("$0.40");
    fireEvent.click(screen.getByRole("button", { name: "Run now" }));
    expect(onStart).toHaveBeenCalled();
  });

  it("starts a run with options", () => {
    const onStart = vi.fn();
    render(<Runs runs={[]} canStart busy={false} error={null} onStart={onStart} onRerun={vi.fn()} />);
    fireEvent.click(screen.getByText("Run options"));
    fireEvent.change(screen.getByLabelText("Ideas to find"), { target: { value: "12" } });
    fireEvent.change(screen.getByLabelText("Research depth"), { target: { value: "deep" } });
    fireEvent.change(screen.getByLabelText("Days to look back"), { target: { value: "14" } });
    fireEvent.click(screen.getByRole("button", { name: "Run with options" }));
    expect(onStart).toHaveBeenCalledWith({ candidate_themes_count: 12, research_depth: "deep", window_days: 14 });
  });

  it("re-runs the stage of a failed run", () => {
    const onRerun = vi.fn();
    const failed = { ...RUN, id: "run-failed", status: "failed", stage: "score" };
    render(<Runs runs={[failed, RUN]} canStart busy={false} error={null} onStart={vi.fn()} onRerun={onRerun} />);
    const buttons = screen.getAllByRole("button", { name: /^Re-run/ });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(onRerun).toHaveBeenCalledWith("run-failed", "score");
  });

  it("hides Run now from viewers", () => {
    const failed = { ...RUN, status: "failed" };
    render(<Runs runs={[failed]} canStart={false} busy={false} error={null} onStart={vi.fn()} onRerun={vi.fn()} />);
    expect(screen.queryByRole("button", { name: /^Re-run/ })).toBeNull();
    expect(screen.queryByText("Run options")).toBeNull();
    expect(screen.queryByRole("button", { name: "Run now" })).toBeNull();
  });

  it("shows Runs in the navigation while the editorial pipeline is on", () => {
    render(
      <AppShell workspaceName="Acme" role="viewer" enabledCapabilities={["editorial-pipeline"]} activeTab="home" onSelectTab={() => {}}>
        <div />
      </AppShell>,
    );
    expect(screen.getByRole("button", { name: "Runs" })).toBeInTheDocument();
  });
});

describe("Site crawl mode", () => {
  it("checks the whole site and shows the findings", () => {
    const onCrawl = vi.fn();
    const props = { report: null, busy: false, error: null, onAudit: vi.fn(), onCrawl };
    const { rerender } = render(<SeoHealth {...props} crawl={null} />);
    fireEvent.click(screen.getByRole("radio", { name: "Whole site (up to 20 pages)" }));
    fireEvent.change(screen.getByLabelText("Page address"), { target: { value: "https://example.com/" } });
    fireEvent.click(screen.getByRole("button", { name: "Check site" }));
    expect(onCrawl).toHaveBeenCalledWith("https://example.com/", { max_pages: 20 });

    rerender(<SeoHealth {...props} crawl={SITE} />);
    expect(screen.getByLabelText("Grade")).toHaveTextContent("B");
    expect(screen.getByText("20 pages checked")).toBeInTheDocument();
    const findings = within(screen.getByRole("list", { name: "Site findings" }));
    expect(findings.getByText("Broken internal links: 1")).toBeInTheDocument();
    expect(findings.getByText("Repeated page titles: 1")).toBeInTheDocument();
    expect(findings.getByText("Pages with no links to them: 0")).toBeInTheDocument();
  });
});
