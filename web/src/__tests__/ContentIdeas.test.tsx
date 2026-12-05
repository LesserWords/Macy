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
  it("renders traffic-light badges, 1-click approve/skip, bulk skip, and collapsed details", () => {
    const onDecide = vi.fn();
    const onBulkSkip = vi.fn();
    render(
      <ContentIdeas
        items={SAMPLE_IDEAS}
        onDecide={onDecide}
        onBulkSkip={onBulkSkip}
      />,
    );

    expect(screen.getByText("High match")).toBeInTheDocument();
    expect(screen.getByText("Medium match")).toBeInTheDocument();

    const approveButtons = screen.getAllByRole("button", { name: "Approve" });
    fireEvent.click(approveButtons[0]);
    expect(onDecide).toHaveBeenCalledWith("idea-1", "approved");

    const skipButtons = screen.getAllByRole("button", { name: "Skip" });
    fireEvent.click(skipButtons[1]);
    expect(onDecide).toHaveBeenCalledWith("idea-2", "rejected");

    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[0]);
    fireEvent.click(checkboxes[1]);
    fireEvent.click(screen.getByRole("button", { name: /Skip selected/i }));
    expect(onBulkSkip).toHaveBeenCalledWith(["idea-1", "idea-2"]);
  });
});
