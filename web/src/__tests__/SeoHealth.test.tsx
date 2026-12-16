import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { SeoHealth, type AuditReport } from "../pages/SeoHealth";

const REPORT: AuditReport = {
  url: "https://example.com",
  overall_score: 82,
  grade: "B",
  categories: {
    onpage: { category: "onpage", weight: 30, score: 70 },
    ai: { category: "ai", weight: 10, score: 90 },
  },
  checks: [
    { check: "alt_text", category: "ai", status: "warning", score: 0.5, detail: "", recommendation: "Add alt text." },
    { check: "title", category: "onpage", status: "error", score: 0, detail: "", recommendation: "Add a page title." },
    { check: "h1", category: "onpage", status: "warning", score: 0.4, detail: "", recommendation: "Use one H1." },
    { check: "canonical", category: "onpage", status: "pass", score: 1, detail: "", recommendation: null },
    { check: "meta", category: "ai", status: "warning", score: 0.8, detail: "", recommendation: "Shorten the meta description." },
  ],
};

describe("SeoHealth", () => {
  it("audits one pasted URL", () => {
    const onAudit = vi.fn();
    render(<SeoHealth report={null} crawl={null} busy={false} error={null} onAudit={onAudit} onCrawl={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Page address"), { target: { value: "https://example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Check page" }));
    expect(onAudit).toHaveBeenCalledWith("https://example.com", { check_external: false });
  });

  it("sends the Advanced options: external links for a page, max pages for a site (M18-06 S16)", () => {
    const onAudit = vi.fn();
    const onCrawl = vi.fn();
    render(<SeoHealth report={null} crawl={null} busy={false} error={null} onAudit={onAudit} onCrawl={onCrawl} />);
    fireEvent.change(screen.getByLabelText("Page address"), { target: { value: "https://example.com" } });
    fireEvent.click(screen.getByText("Advanced"));
    fireEvent.click(screen.getByLabelText("Also check links to other sites"));
    fireEvent.click(screen.getByRole("button", { name: "Check page" }));
    expect(onAudit).toHaveBeenCalledWith("https://example.com", { check_external: true });

    fireEvent.click(screen.getByLabelText("Whole site (up to 20 pages)"));
    const max = screen.getByLabelText("Max pages");
    expect(max).toHaveAttribute("max", "20");
    fireEvent.change(max, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Check site" }));
    expect(onCrawl).toHaveBeenCalledWith("https://example.com", { max_pages: 5 });
  });

  it("shows the grade and the top 3 fixes, errors first", () => {
    render(<SeoHealth report={REPORT} crawl={null} busy={false} error={null} onAudit={vi.fn()} onCrawl={vi.fn()} />);
    expect(screen.getByLabelText("Grade")).toHaveTextContent("B");
    const fixes = within(screen.getByRole("list", { name: "Top 3 fixes" })).getAllByRole("listitem");
    expect(fixes.map((li) => li.textContent)).toEqual(["Add a page title.", "Use one H1.", "Add alt text."]);
  });
});
