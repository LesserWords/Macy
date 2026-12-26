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
  publication: null,
  has_publisher: true,
};

function renderStudio(overrides: Partial<StudioDraft> = {}, error: ApiError | null = null) {
  const handlers = {
    onSave: vi.fn(),
    onCheck: vi.fn(),
    onApprove: vi.fn(),
    onPublish: vi.fn(),
    onAiPreview: vi.fn().mockResolvedValue({
      prompt_text: "P",
      base_body_sha256: "",
      estimate: { status: "unknown", cost_usd: null, calls: 0 },
      budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "0.00", monthly_remaining_usd: "20.00" },
    }),
    onAiAccept: vi.fn().mockResolvedValue(true),
  };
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

  it("edits title, meta, and body inline without YAML frontmatter and saves only changes", async () => {
    const { onSave } = renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Edit text" }));
    const body = screen.getByLabelText("Article body") as HTMLTextAreaElement;
    expect(body.value.startsWith("---")).toBe(false);
    expect(screen.queryByText(/^slug:/)).toBeNull();

    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "New title" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(onSave).toHaveBeenCalledWith({ title: "New title" });
    expect(await screen.findByText(/needs a new quality check/i)).toBeInTheDocument();
  });

  it("shows a full-check action when the draft is back in status draft", () => {
    const { onCheck } = renderStudio({ draft: { ...DRAFT.draft, status: "draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Full check" }));
    expect(onCheck).toHaveBeenCalledWith(false);
  });

  it("renders Fact Check source badges, Quality Checklist, Findings with Ask AI to Fix, and Publish confirm", () => {
    const { onPublish } = renderStudio({ draft: { ...DRAFT.draft, status: "approved" } });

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
    const ai = screen.getByRole("dialog", { name: "Send to AI" });
    expect(within(ai).getByLabelText("What should the AI do?")).toHaveValue("apply_findings");
    expect(within(ai).getByText("1 finding goes with the prompt.")).toBeInTheDocument();
    fireEvent.click(within(ai).getByRole("button", { name: "Discard" }));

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

  it("keeps Ask AI to Fix on any revision and disables Publish before approval", () => {
    const { onApprove } = renderStudio({ draft: { ...DRAFT.draft, revision: 2 } });
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    expect(screen.getByRole("button", { name: "Ask AI to Fix" })).toBeEnabled();
    expect(screen.queryByText(/AI rewrites/)).toBeNull();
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

  it("gives only the server's hint when a proposal accept loses the save race (#221)", () => {
    const hint = "Reload the draft, compare it with the proposal and accept it again.";
    renderStudio({}, new ApiError(409, "DRAFT_CHANGED", "Someone saved this draft after the AI read it.", hint));
    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent("Someone saved this draft after the AI read it.");
    expect(banner).toHaveTextContent(hint);
    expect(banner).not.toHaveTextContent("Run the action again");
  });

  it.each([
    [
      "BRIEF_FORMAT_UNKNOWN",
      "The format of this draft's brief is not installed. Open the Brief tab, choose a format and click Regenerate. Then click Write draft: this draft keeps its old brief.",
    ],
    [
      "BRIEF_FORMAT_REPAIRED",
      "The format of this draft's brief is not installed. Open the Brief tab and click Write draft to write a new draft from the new brief.",
    ],
  ])("says the %s repair in the person's language only (#329)", (code, text) => {
    renderStudio({}, new ApiError(400, code, "Unknown format_slug 'blogg'", "Server hint."));
    expect(screen.getByRole("alert").textContent).toBe(text);
  });

  it("offers Change this passage only on a finding whose quote is in the text (#200)", () => {
    const quoted = (quote: string) => ({ criterion: "tone", severity: "minor", detail: "x", quote });
    renderStudio({
      checklist: {
        ...DRAFT.checklist,
        findings: [quoted("The market grew 8% in Q3."), quoted("Gone sentence."), { criterion: "length", severity: "minor", detail: "Too long" }],
      },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Findings" }));
    const buttons = screen.getAllByRole("button", { name: "Change this passage" });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    const ai = screen.getByRole("dialog", { name: "Send to AI" });
    expect(within(ai).getByLabelText("What should the AI do?")).toHaveValue("change_request");
    expect(within(ai).getByRole("region", { name: "Passage" })).toHaveTextContent("The market grew 8% in Q3.");
  });

  it("offers Change selected text for a selection in the article, not while editing (#200)", () => {
    renderStudio();
    const reading = document.querySelector(".reading")!;
    const range = document.createRange();
    range.selectNodeContents(reading.querySelector("mark")!);
    window.getSelection()!.removeAllRanges();
    window.getSelection()!.addRange(range);
    fireEvent.mouseUp(reading);
    fireEvent.click(screen.getByRole("button", { name: "Change selected text" }));
    const ai = screen.getByRole("dialog", { name: "Send to AI" });
    expect(within(ai).getByRole("region", { name: "Passage" })).toHaveTextContent("The market grew 8% in Q3.");
    fireEvent.click(within(ai).getByRole("button", { name: "Discard" }));
    fireEvent.click(screen.getByRole("button", { name: /Edit/ }));
    expect(screen.queryByRole("button", { name: "Change selected text" })).toBeNull();
  });

  it("hides Change selected text once the selection is cleared outside the article (#224)", () => {
    renderStudio();
    const reading = document.querySelector(".reading")!;
    const range = document.createRange();
    range.selectNodeContents(reading.querySelector("mark")!);
    window.getSelection()!.removeAllRanges();
    window.getSelection()!.addRange(range);
    fireEvent.mouseUp(reading);
    // Pressing the button must not drop the selection first (#224).
    expect(fireEvent.mouseDown(screen.getByRole("button", { name: "Change selected text" }))).toBe(false);
    window.getSelection()!.removeAllRanges();
    fireEvent(document, new Event("selectionchange"));
    expect(screen.queryByRole("button", { name: "Change selected text" })).toBeNull();
  });
});
