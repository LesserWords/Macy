import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { ProposalsInbox, type AiProposal } from "../components/ProposalsInbox";

const DRAFT = { title: "Guide", meta_description: "Short.", body_md: "# Guide\n\nOld line." };
const FRESH: AiProposal = { id: "p-1", body_md: "# Guide\n\nNew line.", title: null, meta_description: null, note: "From my chat", stale: false };
const STALE: AiProposal = { ...FRESH, id: "p-2", stale: true };

function setup(proposals: AiProposal[], readOnlyReason?: string) {
  const onAccept = vi.fn();
  const onDiscard = vi.fn();
  render(<ProposalsInbox draft={DRAFT} proposals={proposals} readOnlyReason={readOnlyReason} onAccept={onAccept} onDiscard={onDiscard} />);
  return { onAccept, onDiscard };
}

afterEach(cleanup);

describe("ProposalsInbox", () => {
  it("renders nothing without proposals", () => {
    const { container } = render(<ProposalsInbox draft={DRAFT} proposals={[]} onAccept={vi.fn()} onDiscard={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows the diff and accepts a current proposal without confirmation", () => {
    const { onAccept } = setup([FRESH]);
    expect(screen.getByText("From my chat")).toBeTruthy();
    expect(screen.getByText("New line.").closest("ins")).not.toBeNull();
    expect(screen.getByText("Old line.").closest("del")).not.toBeNull();
    expect(screen.queryByText("Based on an older version")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(onAccept).toHaveBeenCalledWith("p-1", false);
  });

  it("marks a stale proposal and accepts it only as Accept anyway", () => {
    const { onAccept } = setup([STALE]);
    expect(screen.getByText("Based on an older version")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Accept anyway" }));
    expect(onAccept).toHaveBeenCalledWith("p-2", true);
  });

  it("shows a slot proposal as a diff of the slot prompt", () => {
    const slotRow: AiProposal = { ...FRESH, id: "p-3", kind: "image_prompt", slot_id: "chart", body_md: "Line chart of sales", note: null };
    const onAccept = vi.fn();
    render(
      <ProposalsInbox
        draft={DRAFT}
        slots={[{ id: "chart", prompt: "Sales chart" }]}
        proposals={[slotRow]}
        onAccept={onAccept}
        onDiscard={vi.fn()}
      />,
    );
    expect(screen.queryByText("Image prompt: chart")).not.toBeNull();
    expect(screen.queryByText("Line chart of sales")?.closest("ins")).toBeTruthy();
    expect(screen.queryByText("Sales chart")?.closest("del")).toBeTruthy();
    expect(screen.queryByText("Body")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    expect(onAccept).toHaveBeenCalledWith("p-3", false);
  });

  it("discards, and disables both actions with the reason for a viewer", () => {
    const { onDiscard } = setup([FRESH]);
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(onDiscard).toHaveBeenCalledWith("p-1");
    cleanup();
    setup([FRESH], "Viewers cannot change drafts");
    for (const name of ["Accept", "Discard"]) {
      const btn = screen.getByRole("button", { name });
      expect((btn as HTMLButtonElement).disabled).toBe(true);
      expect(btn.getAttribute("title")).toBe("Viewers cannot change drafts");
    }
  });
});
