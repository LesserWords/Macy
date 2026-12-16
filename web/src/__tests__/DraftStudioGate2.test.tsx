import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";

const DRAFT = {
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
  checklist: { verdict: "pass", score: 91.5, checks: {}, findings: [] },
  can_ask_ai_fix: true,
  publication: null,
  has_publisher: true,
  cost: { run_usd: "0.079500", draft_usd: "0.030000" },
} as StudioDraft;

// Props S6 adds; typed loosely so this file compiles before they exist.
type Extra = Record<string, unknown>;

function renderStudio(overrides: Partial<StudioDraft> = {}, extra: Extra = {}) {
  const handlers = {
    onSave: vi.fn(),
    onCheck: vi.fn(),
    onFix: vi.fn(),
    onApprove: vi.fn(),
    onPublish: vi.fn(),
    onDecline: vi.fn(),
    onPreviewVerify: vi.fn().mockResolvedValue({ claims_count: 2, estimate_usd: "0.030000", cost_tracked: true }),
    onVerify: vi.fn().mockResolvedValue({
      results: [
        { claim: "The market grew 8% in Q3.", verdict: "supported" },
        { claim: "Digital lenses raise ticket size.", verdict: "unverifiable" },
      ],
    }),
    ...extra,
  };
  const Studio = DraftStudio as unknown as (props: Extra) => ReturnType<typeof DraftStudio>;
  render(<Studio data={{ ...DRAFT, ...overrides }} error={null} {...handlers} />);
  return handlers;
}

describe("DraftStudio Gate 2 (M18-06 S6)", () => {
  it("declines a draft with a note", () => {
    const { onDecline } = renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    const dialog = screen.getByRole("dialog", { name: "Decline this draft?" });
    fireEvent.change(within(dialog).getByLabelText("Note (optional)"), { target: { value: "angle is off-brand" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Decline draft" }));
    expect(onDecline).toHaveBeenCalledWith("angle is off-brand");
  });

  it("offers a free quick check next to the full check", () => {
    const { onCheck } = renderStudio({ draft: { ...DRAFT.draft, status: "draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Quick check (free)" }));
    fireEvent.click(screen.getByRole("button", { name: "Full check" }));
    expect(onCheck.mock.calls).toEqual([[true], [false]]);
  });

  it("previews the re-verify cost, then shows each claim's verdict", async () => {
    const { onPreviewVerify, onVerify } = renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Re-verify claims" }));
    expect(onPreviewVerify).toHaveBeenCalled();
    expect(await screen.findByText("Re-verify 2 claims for about $0.03?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Re-verify now" }));
    expect(onVerify).toHaveBeenCalled();
    await waitFor(() => expect(screen.getByText("Supported")).toBeInTheDocument());
    expect(screen.getByText("Can't verify")).toBeInTheDocument();
  });

  it("says when the re-verify cost is unknown", async () => {
    renderStudio({}, {
      onPreviewVerify: vi.fn().mockResolvedValue({ claims_count: 2, estimate_usd: null, cost_tracked: true }),
    });
    fireEvent.click(screen.getByRole("button", { name: "Re-verify claims" }));
    expect(await screen.findByText("Re-verify 2 claims? Cost unknown.")).toBeInTheDocument();
  });

  it("shows run and draft cost and the publication in the sticky bar", () => {
    renderStudio({
      draft: { ...DRAFT.draft, status: "published" },
      publication: { status: "published", url: "https://blog.example.com/retail", published_at: "2026-12-10T12:00:00Z" },
    });
    expect(screen.getByText("Run $0.08 · this draft $0.03")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Published/ })).toHaveAttribute("href", "https://blog.example.com/retail");
  });

  it("shows the decline note on a declined draft", () => {
    renderStudio({ draft: { ...DRAFT.draft, status: "declined", decision_note: "angle is off-brand" } as StudioDraft["draft"] });
    expect(screen.getByText("angle is off-brand")).toBeInTheDocument();
  });

  it("disables Gate 2 actions with the reason for a viewer", () => {
    renderStudio({}, { readOnlyReason: "Viewers can read drafts but not change them." });
    const decline = screen.getByRole("button", { name: "Decline" });
    expect(decline).toBeDisabled();
    expect(decline).toHaveAttribute("title", "Viewers can read drafts but not change them.");
    expect(screen.getByRole("button", { name: "Re-verify claims" })).toBeDisabled();
  });
});
