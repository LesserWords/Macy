import { App } from "../App";
import i18n from "../i18n";
import { deferred, draftRoutes, json, stubApp } from "../test/appStub";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
  publication: null,
  has_publisher: true,
  cost: { run_usd: "0.079500", draft_usd: "0.030000" },
} as StudioDraft;

type Props = Parameters<typeof DraftStudio>[0];

function renderStudio(overrides: Partial<StudioDraft> = {}, extra: Partial<Props> = {}) {
  const handlers = {
    onSave: vi.fn(),
    onCheck: vi.fn(),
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
  };
  render(<DraftStudio data={{ ...DRAFT, ...overrides }} error={null} {...handlers} {...extra} />);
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
    expect(await screen.findByText("Re-verify 2 claims? Recent re-checks averaged $0.03 per draft.")).toBeInTheDocument();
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
    expect(screen.getByText("Run $0.08, including $0.03 of re-checks on this draft")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Published/ })).toHaveAttribute("href", "https://blog.example.com/retail");
  });

  it("flags a draft that only had the quick check", () => {
    renderStudio({ checklist: { ...DRAFT.checklist, score: null } });
    expect(screen.getByText("Quick check only — no AI review")).toBeInTheDocument();
  });

  it("does not flag a scored draft", () => {
    renderStudio();
    expect(screen.queryByText("Quick check only — no AI review")).toBeNull();
  });

  it("shows the decline note on a declined draft", () => {
    renderStudio({ draft: { ...DRAFT.draft, status: "declined", decision_note: "angle is off-brand" } as StudioDraft["draft"] });
    expect(screen.getByText("angle is off-brand")).toBeInTheDocument();
  });

  it("does not offer to re-verify a draft with no claims", async () => {
    renderStudio({}, {
      onPreviewVerify: vi.fn().mockResolvedValue({ claims_count: 0, estimate_usd: null, cost_tracked: true }),
    });
    fireEvent.click(screen.getByRole("button", { name: "Re-verify claims" }));
    expect(await screen.findByRole("button", { name: "Re-verify now" })).toBeDisabled();
  });

  it("keeps the page alive when the preview fails", async () => {
    const onPreviewVerify = vi.fn().mockRejectedValue(new Error("403"));
    renderStudio({}, { onPreviewVerify });
    fireEvent.click(screen.getByRole("button", { name: "Re-verify claims" }));
    await waitFor(() => expect(onPreviewVerify).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Re-verify claims" })).toBeInTheDocument();
  });

  it("disables Gate 2 actions with the reason for a viewer", () => {
    renderStudio({}, { readOnlyReason: "Viewers can read drafts but not change them." });
    const decline = screen.getByRole("button", { name: "Decline" });
    expect(decline).toBeDisabled();
    expect(decline).toHaveAttribute("title", "Viewers can read drafts but not change them.");
    expect(screen.getByRole("button", { name: "Re-verify claims" })).toBeDisabled();
  });

  it("asks before approving a draft that only had the quick check (#229)", () => {
    const { onApprove } = renderStudio({ checklist: { ...DRAFT.checklist, score: null } });
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Approve without AI review?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve anyway" }));
    expect(onApprove).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog", { name: "Approve without AI review?" })).toBeNull();
  });

  it("sends nothing when the quick-check approval is cancelled (#229)", () => {
    const { onApprove } = renderStudio({ checklist: { ...DRAFT.checklist, score: null } });
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Approve without AI review?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(onApprove).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog", { name: "Approve without AI review?" })).toBeNull();
  });

  it("asks before approve and next on a quick-check-only draft (#229)", () => {
    const onApproveNext = vi.fn();
    const { onApprove } = renderStudio({ checklist: { ...DRAFT.checklist, score: null } }, { nextCount: 2, onApproveNext });
    fireEvent.click(screen.getByRole("button", { name: "Approve & next (2)" }));
    expect(onApproveNext).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Approve without AI review?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve anyway" }));
    expect(onApproveNext).toHaveBeenCalledTimes(1);
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("approves a scored draft in one click (#229)", () => {
    const { onApprove } = renderStudio();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(onApprove).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("The reason of a failed publish is kept (#331)", () => {
  const REASON = "Publishing failed: Connection refused";
  const failed = () => json({ status: "failed", error: "Connection refused" });

  async function publish(answer: () => Response | Promise<Response>) {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/rascunhos/d-1");
    const routes = draftRoutes("approved", { publication: { status: "failed" } });
    stubApp({ on: (path) => (path === "/api/v1/drafts/d-1/publish" ? answer() : routes(path)) });
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, publish", hidden: true }));
  }
  const drafts = () =>
    within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: /^Drafts/ });

  it("survives a click on the open Drafts tab", async () => {
    await publish(failed);
    await screen.findByText(REASON);
    fireEvent.click(drafts());
    expect(screen.getByText(REASON)).toBeInTheDocument();
  });

  it("survives leaving the draft before the publish answers", async () => {
    const held = deferred();
    await publish(() => held.promise);
    fireEvent.click(screen.getByRole("button", { name: "Back to drafts" }));
    const card = await screen.findByRole("button", { name: /Shade trees/ });
    await act(async () => {
      held.release(failed());
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    fireEvent.click(card);
    expect(await screen.findByText(REASON)).toBeInTheDocument();
  });
});

describe("The reason of a failed publish ends when the draft is published after it (#353)", () => {
  const REASON = "Publishing failed: Connection refused";
  const first = { destination: "ghost", mode: "live", status: "published", url: "https://blog.example.test/a", published_at: "2026-12-01T10:00:00Z" };
  const drafts = { name: /Shade trees/ };

  /** A publish that fails, then the draft opened again with the publications of `later`. */
  async function reopen(before: object[], later: object[]) {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/rascunhos/d-1");
    let publications = before;
    const row = before[0] ?? { destination: "ghost", mode: "live", url: null, published_at: null };
    stubApp({
      on: (path) =>
        path === "/api/v1/drafts/d-1/publish"
          ? json({ ...row, status: "failed", error: "Connection refused" })
          : draftRoutes("approved", { publication: publications[0] ?? null, publications })(path),
    });
    render(<App />);
    await waitFor(() => expect((screen.getByRole("button", { name: "Publish" }) as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, publish", hidden: true }));
    await screen.findByText(REASON);
    publications = later;
    fireEvent.click(screen.getByRole("button", { name: "Back to drafts" }));
    fireEvent.click(await screen.findByRole("button", drafts));
    await screen.findByRole("heading", { level: 1, name: "Shade trees" });
  }

  it("after a first publish by someone else", async () => {
    await reopen([], [first]);
    expect(screen.queryByText(REASON)).toBeNull();
    vi.unstubAllGlobals();
  });

  it("after a re-publish by someone else", async () => {
    await reopen([first], [{ ...first, published_at: "2026-12-02T10:00:00Z" }]);
    expect(screen.queryByText(REASON)).toBeNull();
    vi.unstubAllGlobals();
  });

  it("but not because of the publication from before the failure", async () => {
    await reopen([first], [first]);
    expect(screen.getByText(REASON)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});

describe("A failed re-publish of a published draft says why (#331)", () => {
  it("shows the reason", async () => {
    await i18n.changeLanguage("en-US");
    window.history.replaceState(null, "", "/rascunhos/d-1");
    const routes = draftRoutes("published", { publication: { status: "published" } });
    stubApp({
      on: (path) => (path === "/api/v1/drafts/d-1/publish" ? json({ status: "failed", error: "Connection refused" }) : routes(path)),
    });
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, publish", hidden: true }));
    expect(await screen.findByText("Publishing failed: Connection refused")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});

describe("The warning about sources Macy did not check has a name (#350)", () => {
  it.each([
    ["en-US", "Findings", "Quality Checklist", "Sources Macy did not check", "Cited sources checked by Macy", "Needs attention", "Passed"],
    ["pt-BR", "Apontamentos", "Lista de qualidade", "Fontes que o Macy não verificou", "Fontes citadas verificadas pelo Macy", "Requer atenção", "Passou"],
  ])("in %s", async (lang, findings, quality, finding, check, open, passed) => {
    await i18n.changeLanguage(lang);
    renderStudio({
      checklist: {
        verdict: "pass",
        score: 90,
        checks: { language_match: { passed: true }, sources_checked_by_macy: { passed: false } },
        findings: [{ criterion: "sources_checked_by_macy", severity: "minor", detail: "source not checked by Macy: https://example.com/r (no date)" }],
      },
    });
    fireEvent.click(screen.getByRole("tab", { name: findings }));
    expect(screen.queryByText(finding)).not.toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: quality }));
    const rows = screen.getAllByRole("listitem").map((row) => row.textContent ?? "");
    // The state is text: the icon alone is hidden from assistive technology.
    expect(rows.find((row) => row.startsWith(check))).toBe(`${check}${open}`);
    expect(rows.filter((row) => row.endsWith(passed)).length).toBe(1);
    await i18n.changeLanguage("en-US");
  });
});
