import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ApiError } from "../lib/api";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";

const DRAFT: StudioDraft = {
  draft: {
    id: "d-1",
    revision: 0,
    status: "pass",
    title: "Retail growth guide",
    meta_description: "How stores grow margin.",
    slug: "retail-growth-guide",
    body_md: "# Retail growth guide\n\nThe market grew 8% in Q3.",
  },
  claims: [
    { idx: 0, text: "The market grew 8% in Q3.", document_title: "Retail report", document_url: "https://example.com/r" },
    { idx: 1, text: "Digital lenses raise ticket size.", document_title: null, document_url: null },
  ],
  checklist: {
    verdict: "pass",
    score: 91.5,
    checks: { language_match: { passed: true }, word_count: { passed: false } },
    findings: [{ criterion: "clarity_and_structure", severity: "minor", detail: "Tighten the intro." }],
  },
  can_ask_ai_fix: true,
  publication: null,
  has_publisher: true,
};

function renderStudio(overrides: Partial<StudioDraft> = {}, error: ApiError | null = null) {
  const handlers = { onSave: vi.fn(), onCheck: vi.fn(), onFix: vi.fn(), onApprove: vi.fn(), onPublish: vi.fn() };
  render(<DraftStudio data={{ ...DRAFT, ...overrides }} error={error} {...handlers} />);
  return handlers;
}

describe("DraftStudio", () => {
  it("lists the reviewer's human-input notes under Findings", () => {
    renderStudio({ review: { verdict: "pass", human_input_notes: ["Ask one store owner for a real case."] } });
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    const notes = screen.getByRole("region", { name: "What only you can add" });
    expect(within(notes).getByText("Ask one store owner for a real case.")).toBeInTheDocument();
  });

  it("opens in reading mode with a glance strip and no form fields", () => {
    renderStudio();
    expect(screen.queryByLabelText("Article body")).toBeNull();
    expect(screen.getByRole("heading", { level: 1, name: "Retail growth guide" })).toBeInTheDocument();
    expect(within(screen.getByRole("article")).getByText("The market grew 8% in Q3.")).toBeInTheDocument();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
    expect(screen.getByText("92")).toBeInTheDocument();
  });

  it("edits title, meta, and body inline without YAML frontmatter and saves only changes", () => {
    const { onSave } = renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Edit text" }));
    const body = screen.getByLabelText("Article body") as HTMLTextAreaElement;
    expect(body.value.startsWith("---")).toBe(false);
    expect(screen.queryByText(/^slug:/)).toBeNull();

    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "New title" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(onSave).toHaveBeenCalledWith({ title: "New title" });
    expect(screen.getByText(/needs a new quality check/i)).toBeInTheDocument();
  });

  it("shows a full-check action when the draft is back in status draft", () => {
    const { onCheck } = renderStudio({ draft: { ...DRAFT.draft, status: "draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Full check" }));
    expect(onCheck).toHaveBeenCalledWith(false);
  });

  it("renders Fact Check source badges, Quality Checklist, Findings with Ask AI to Fix, and Publish confirm", () => {
    const { onFix, onPublish } = renderStudio({ draft: { ...DRAFT.draft, status: "approved" } });

    fireEvent.click(screen.getByRole("tab", { name: "Fact Check" }));
    expect(screen.getByText("Verified source")).toBeInTheDocument();
    expect(screen.getByText("No source")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Retail report" })).toHaveAttribute("href", "https://example.com/r");

    fireEvent.click(screen.getByRole("tab", { name: "Quality Checklist" }));
    expect(screen.getByText("Language matches the campaign")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    expect(screen.getByText("Clear structure")).toBeInTheDocument();
    expect(screen.getByText("Tighten the intro.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Ask AI to Fix" }));
    expect(onFix).toHaveBeenCalledWith(["clarity_and_structure"]);

    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    const dialog = screen.getByRole("dialog");
    expect(onPublish).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, publish" }));
    expect(onPublish).toHaveBeenCalledWith(undefined);
  });

  it("keeps the publisher default unless the editor picks draft or live (M18-06 S16)", () => {
    const { onPublish } = renderStudio({ draft: { ...DRAFT.draft, status: "approved" } });
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("radio", { name: "Publisher default" })).toBeChecked();
    expect(within(dialog).getByRole("radio", { name: "Draft (not public)" })).not.toBeChecked();
    fireEvent.click(within(dialog).getByRole("radio", { name: "Live (public)" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Yes, publish" }));
    expect(onPublish).toHaveBeenCalledWith("live");
  });

  it("disables Ask AI to Fix after the last AI revision and Publish before approval", () => {
    const { onApprove } = renderStudio({ can_ask_ai_fix: false });
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    expect(screen.getByRole("button", { name: "Ask AI to Fix" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).toHaveBeenCalled();
  });

  it("shows budget errors as a friendly banner with no technical details", () => {
    const err = new ApiError(402, "BUDGET_CAP_EXCEEDED", "Run abc cap exceeded: 2.0000 USD", "Raise your cap.");
    renderStudio({}, err);
    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent("You reached your spending limit");
    expect(banner).toHaveTextContent("Raise your cap.");
    expect(banner).not.toHaveTextContent("USD");
    expect(banner).not.toHaveTextContent("Traceback");
  });
});
