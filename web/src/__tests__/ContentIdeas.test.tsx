import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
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
  },
  {
    id: "idea-2",
    title: "Quick SEO Glossary",
    primaryKeyword: "seo glossary",
    score: 62,
    funnelStage: "tofu",
    angle: "Beginner reference",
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
});
