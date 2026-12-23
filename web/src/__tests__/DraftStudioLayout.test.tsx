import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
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
    checks: { language_match: { passed: true } },
    findings: [{ criterion: "clarity_and_structure", severity: "minor", detail: "Tighten the intro." }],
  },
  publication: null,
  has_publisher: true,
};

function screenWidth(wide: boolean) {
  const state = { wide, listeners: [] as ((e: { matches: boolean }) => void)[] };
  vi.stubGlobal("matchMedia", (query: string) => ({
    get matches() {
      return state.wide && query.includes("min-width");
    },
    media: query,
    addEventListener: (_: string, fn: (e: { matches: boolean }) => void) => state.listeners.push(fn),
    removeEventListener: () => {},
  }));
  return (next: boolean) =>
    act(() => {
      state.wide = next;
      state.listeners.forEach((fn) => fn({ matches: next }));
    });
}

function renderStudio() {
  render(
    <DraftStudio data={DRAFT} error={null} onSave={vi.fn()} onCheck={vi.fn()} onApprove={vi.fn()} onPublish={vi.fn()} />,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Draft Studio reading layout (M18-06 S1)", () => {
  it("keeps the notes panel in its own scroll region on wide screens", () => {
    screenWidth(true);
    renderStudio();
    const panel = screen.getByRole("complementary", { name: "Notes" });
    expect(panel.className).toMatch(/lg:overflow-y-auto/);
    expect(panel.className).toMatch(/lg:max-h-/);
    expect(screen.queryByRole("button", { name: /^Notes \(/ })).toBeNull();
  });

  it("opens the notes as a drawer from Notes (n) on narrow screens and closes it on Escape", () => {
    screenWidth(false);
    renderStudio();
    expect(screen.queryByRole("complementary")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Notes (3)" }));
    const drawer = screen.getByRole("dialog", { name: "Notes" });
    expect(within(drawer).getByRole("tab", { name: "Fact Check" })).toBeInTheDocument();
    fireEvent(drawer, new Event("cancel", { cancelable: true }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("closes the drawer from Close notes and returns focus to Notes (n)", () => {
    screenWidth(false);
    renderStudio();
    const notes = screen.getByRole("button", { name: "Notes (3)" });
    fireEvent.click(notes);
    fireEvent.click(within(screen.getByRole("dialog", { name: "Notes" })).getByRole("button", { name: "Close notes" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(notes).toHaveFocus();
  });

  it("closes on a backdrop click but not on a click inside the drawer", () => {
    screenWidth(false);
    renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Notes (3)" }));
    const drawer = screen.getByRole("dialog", { name: "Notes" });
    fireEvent.click(within(drawer).getByRole("region", { name: "Notes" }));
    expect(screen.getByRole("dialog", { name: "Notes" })).toBeInTheDocument();
    fireEvent.click(drawer);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("returns focus to the citation that opened the drawer", () => {
    screenWidth(false);
    renderStudio();
    const cite = screen.getByRole("link", { name: "Source 1" });
    fireEvent.click(cite);
    fireEvent.click(within(screen.getByRole("dialog", { name: "Notes" })).getByRole("button", { name: "Close notes" }));
    expect(cite).toHaveFocus();
  });

  it("does not queue the drawer for a citation chosen on a wide screen", () => {
    const setWide = screenWidth(true);
    renderStudio();
    fireEvent.click(screen.getByRole("link", { name: "Source 1" }));
    setWide(false);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("opens the drawer on the source when a citation is chosen on a narrow screen", () => {
    screenWidth(false);
    renderStudio();
    fireEvent.click(screen.getByRole("link", { name: "Source 1" }));
    const drawer = screen.getByRole("dialog", { name: "Notes" });
    expect(within(drawer).getByRole("tab", { name: "Fact Check" })).toHaveAttribute("aria-selected", "true");
    expect(within(drawer).getByRole("link", { name: "Retail report" })).toBeInTheDocument();
  });

  it("links a review finding and its passage both ways, and keeps a lost passage listed (M18-06 S2)", () => {
    screenWidth(true);
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const body = "# Retail growth guide\n\nOur customers love it. The market grew 8% in Q3.\n\nSales **doubled** last year. Stores keep more stock.";
    const quoted = (criterion: string, quote: string) => ({ criterion, severity: "major", detail: `About: ${quote}`, responsible_module: "write", quote });
    const findings = [
      quoted("invented_experience", "Our customers love it."),
      quoted("generic_section", "Stores keep more stock."),
      { criterion: "voice_drift", severity: "minor", detail: '"A sentence the editor removed." is off voice', responsible_module: "write" },
      quoted("unsupported_claim", "Sales **doubled** last year."),
    ];
    render(
      <DraftStudio
        data={{ ...DRAFT, draft: { ...DRAFT.draft, body_md: body }, review: { verdict: "revision", human_input_notes: [], findings } }}
        error={null}
        onSave={vi.fn()}
        onCheck={vi.fn()}
        onApprove={vi.fn()}
        onPublish={vi.fn()}
      />,
    );
    const panel = screen.getByRole("complementary", { name: "Notes" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Findings" }));
    const item = (detail: RegExp) => within(panel).getByText(detail).closest("li") as HTMLElement;
    expect(within(panel).getByText("Tighten the intro.")).toBeInTheDocument();
    // The removed sentence has no passage to scroll to.
    const lost = item(/A sentence the editor removed/);
    expect(within(lost).getByText("Not found in the text")).toBeInTheDocument();
    expect(within(lost).queryByRole("button", { name: "Show in text" })).toBeNull();

    // A quote over emphasis is found, and its mark splits around the bold word.
    fireEvent.click(within(item(/About: Sales/)).getByRole("button", { name: "Show in text" }));
    const article = within(screen.getByRole("article"));
    expect(article.getByText("doubled").closest("mark")).toHaveClass("anchor-active");
    expect(article.getByText("Sales").closest("mark")).toHaveFocus();

    fireEvent.click(within(item(/About: Our customers/)).getByRole("button", { name: "Show in text" }));
    const passage = article.getByText("Our customers love it.");
    expect(passage).toHaveClass("anchor-active");
    expect(passage).toHaveFocus();
    expect(scroll).toHaveBeenCalledTimes(2);

    fireEvent.click(within(panel).getByRole("tab", { name: "Fact Check" }));
    expect(scroll).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole("link", { name: "Open finding C" }));
    expect(within(panel).getByRole("tab", { name: "Findings" })).toHaveAttribute("aria-selected", "true");
    expect(item(/About: Stores keep/)).toHaveAttribute("aria-current", "true");
    expect(item(/About: Stores keep/)).toHaveFocus();
    expect(item(/About: Our customers/)).not.toHaveAttribute("aria-current");
    expect(passage).not.toHaveClass("anchor-active");
  });

  it("scrolls from a fact to its passage, and says when a fact is not in the text (M18-06 S2)", () => {
    screenWidth(true);
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    renderStudio();
    const panel = screen.getByRole("complementary", { name: "Notes" });
    const unsourced = within(panel).getByText("Digital lenses raise ticket size.").closest("li") as HTMLElement;
    expect(within(unsourced).getByText("Not found in the text")).toBeInTheDocument();
    fireEvent.click(within(panel).getByRole("button", { name: "Show in text" }));
    expect(scroll.mock.contexts[0]).toBe(within(screen.getByRole("article")).getByText("The market grew 8% in Q3."));
  });

  it("marks a finding that overlaps a fact (M18-06 S2 review)", () => {
    screenWidth(true);
    const body = "# Retail growth guide\n\nOur customers love it. The market grew 8% in Q3. Our customers love it.";
    const findings = [
      { criterion: "generic_section", severity: "major", detail: "x", responsible_module: "write", quote: "love it. The market grew" },
    ];
    render(
      <DraftStudio
        data={{ ...DRAFT, draft: { ...DRAFT.draft, body_md: body }, review: { verdict: "revision", human_input_notes: [], findings } }}
        error={null}
        onSave={vi.fn()}
        onCheck={vi.fn()}
        onApprove={vi.fn()}
        onPublish={vi.fn()}
      />,
    );
    const article = within(screen.getByRole("article"));
    expect(article.getByRole("link", { name: "Source 1" })).toBeInTheDocument();
    expect(article.getByRole("link", { name: "Open finding B" })).toBeInTheDocument();
    expect(article.getByText("The market grew").closest("mark.cite-finding")).not.toBeNull();
  });

  it("letters findings past Z as AA, AB, … so they never read as source numbers", () => {
    screenWidth(true);
    const many = Array.from({ length: 28 }, (_, i) => ({ criterion: `c${i}`, severity: "minor", detail: `Finding ${i}` }));
    render(
      <DraftStudio
        data={{ ...DRAFT, checklist: { ...DRAFT.checklist, findings: many } }}
        error={null}
        onSave={vi.fn()}
        onCheck={vi.fn()}
        onApprove={vi.fn()}
        onPublish={vi.fn()}
      />,
    );
    const panel = screen.getByRole("complementary", { name: "Notes" });
    fireEvent.click(within(panel).getByRole("tab", { name: "Findings" }));
    expect(within(panel).getByText("Finding 26").closest("li")).toHaveTextContent(/^AA\./);
    expect(within(panel).getByText("Finding 27").closest("li")).toHaveTextContent(/^AB\./);
  });
});

describe("The reason line does not move the decision bar (#331)", () => {
  it("lies outside the flow of the bar", () => {
    renderStudio();
    const line = document.getElementById("studio-unsaved") as HTMLElement;
    expect(line.parentElement?.className).toContain("absolute");
  });
});
