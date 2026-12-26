import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { ContentIdeas, type ContentIdeaItem } from "../pages/ContentIdeas";

const SAMPLE_IDEAS: ContentIdeaItem[] = [
  {
    id: "idea-1",
    title: "B2B Content Ops Checklist",
    primaryKeyword: "content ops",
    score: 88,
    funnelStage: "mofu",
    angle: "Practical team workflow",
    runId: "run-1",
  },
  {
    id: "idea-2",
    title: "Quick SEO Glossary",
    primaryKeyword: "seo glossary",
    score: 62,
    funnelStage: "tofu",
    angle: "Beginner reference",
    runId: "run-1",
  },
];

describe("ContentIdeas", () => {
  it("renders match badges and bulk-skips selected cards", () => {
    const onDecide = vi.fn();
    const onBulkDecide = vi.fn();
    render(
      <ContentIdeas
        items={SAMPLE_IDEAS}
        onDecide={onDecide}
        onBulkDecide={onBulkDecide}
      />,
    );

    expect(screen.getByText("High match")).toBeInTheDocument();
    expect(screen.getByText("Medium match")).toBeInTheDocument();

    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);
    fireEvent.click(checkboxes[1]);
    fireEvent.click(screen.getByRole("button", { name: /Skip selected/i }));
    expect(onBulkDecide).toHaveBeenCalledWith(["idea-1", "idea-2"], "rejected");
    expect(screen.queryByText("B2B Content Ops Checklist")).toBeNull();
    expect(screen.getByText("No new ideas waiting right now.")).toBeInTheDocument();
  });

  it("decides one card in one click and takes it off the list", () => {
    const onDecide = vi.fn();
    render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={onDecide} onBulkDecide={vi.fn()} />);

    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[0]);
    expect(onDecide).toHaveBeenCalledWith("idea-1", "approved");
    expect(screen.queryByText("B2B Content Ops Checklist")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(onDecide).toHaveBeenCalledWith("idea-2", "rejected");
    expect(screen.queryByText("Quick SEO Glossary")).toBeNull();
  });

  afterEach(() => vi.restoreAllMocks());

  it("approves with brief options and a note", () => {
    const onDecide = vi.fn();
    render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={onDecide} onBulkDecide={vi.fn()} />);

    const card = screen.getByRole("article", { name: "B2B Content Ops Checklist" });
    fireEvent.click(within(card).getByText("Brief options and note"));
    fireEvent.change(within(card).getByLabelText("Research depth"), { target: { value: "deep" } });
    fireEvent.change(within(card).getByLabelText("Format"), { target: { value: "blog-long" } });
    fireEvent.change(within(card).getByLabelText("Funnel stage"), { target: { value: "bofu" } });
    fireEvent.change(within(card).getByLabelText("Note"), { target: { value: "Lead with pricing" } });
    fireEvent.click(within(card).getByRole("button", { name: "Approve with options" }));

    expect(onDecide).toHaveBeenCalledWith("idea-1", "approved", {
      note: "Lead with pricing",
      briefOptions: { research_depth: "deep", format_slug: "blog-long", funnel_stage: "bofu" },
    });
    expect(screen.queryByText("B2B Content Ops Checklist")).toBeNull();
  });

  it("skips the rest of the run after a confirm that names the count", () => {
    const onRejectRest = vi.fn();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    render(
      <ContentIdeas items={SAMPLE_IDEAS} onDecide={vi.fn()} onBulkDecide={vi.fn()} onRejectRest={onRejectRest} />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Skip the rest (2)" }));
    expect(confirm).toHaveBeenLastCalledWith("Skip the 2 ideas of this run that still wait for a decision? You cannot undo this.");
    expect(onRejectRest).not.toHaveBeenCalled();
    expect(screen.getByText("Quick SEO Glossary")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "Skip the rest (1)" }));
    expect(confirm).toHaveBeenLastCalledWith("Skip 1 idea of this run that still waits for a decision? You cannot undo this.");
    expect(onRejectRest).toHaveBeenCalledWith("run-1", ["idea-2"]);
    expect(screen.getByText("No new ideas waiting right now.")).toBeInTheDocument();
  });

  it("disables decisions with a reason when the role cannot decide", () => {
    render(
      <ContentIdeas
        items={SAMPLE_IDEAS}
        onDecide={vi.fn()}
        onBulkDecide={vi.fn()}
        onRejectRest={vi.fn()}
        readOnlyReason="Only the person who created the campaign decides ideas."
      />,
    );

    const rest = screen.getByRole("button", { name: "Skip the rest (2)" });
    expect(rest).toBeDisabled();
    expect(rest).toHaveAttribute("title", "Only the person who created the campaign decides ideas.");
    for (const btn of screen.getAllByRole("button", { name: "Approve" })) expect(btn).toBeDisabled();
    expect(screen.getAllByRole("button", { name: "Approve with options", hidden: true })[0]).toBeDisabled();
  });

  it("brings a card back when its decision fails", async () => {
    const onDecide = vi.fn().mockResolvedValue(false);
    render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={onDecide} onBulkDecide={vi.fn()} />);

    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[0]);
    await waitFor(() => expect(screen.getByText("B2B Content Ops Checklist")).toBeInTheDocument());
  });

  it("keeps a card hidden when its decision lands", async () => {
    const onDecide = vi.fn().mockResolvedValue(true);
    render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={onDecide} onBulkDecide={vi.fn()} />);

    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[0]);
    await act(async () => {});
    expect(screen.queryByText("B2B Content Ops Checklist")).toBeNull();
  });

  it("drops selected ids that the reload no longer lists", async () => {
    const onBulkDecide = vi.fn().mockResolvedValue(false);
    const { rerender } = render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={vi.fn()} onBulkDecide={onBulkDecide} />);

    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    fireEvent.click(screen.getAllByRole("checkbox")[1]);
    fireEvent.click(screen.getByRole("button", { name: /Skip selected/i }));
    await act(async () => {});
    rerender(<ContentIdeas items={[SAMPLE_IDEAS[1]]} onDecide={vi.fn()} onBulkDecide={onBulkDecide} />);

    expect(screen.getByRole("button", { name: "Skip selected (1)" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Skip selected (1)" }));
    expect(onBulkDecide).toHaveBeenLastCalledWith(["idea-2"], "rejected");
  });

  it("keeps the selection of cards whose bulk decision failed", async () => {
    const onBulkDecide = vi.fn().mockResolvedValue(false);
    render(<ContentIdeas items={SAMPLE_IDEAS} onDecide={vi.fn()} onBulkDecide={onBulkDecide} />);

    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    fireEvent.click(screen.getByRole("button", { name: /Skip selected/i }));
    await waitFor(() => expect(screen.getByText("B2B Content Ops Checklist")).toBeInTheDocument());
    expect(screen.getAllByRole("checkbox")[0]).toBeChecked();
  });
});
