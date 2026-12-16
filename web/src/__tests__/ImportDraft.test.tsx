import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import "../i18n";
import { ImportDraft } from "../components/ImportDraft";

const open = () => fireEvent.click(screen.getByRole("button", { name: "Import draft" }));

describe("Import draft (M18-06 S14)", () => {
  it("imports Markdown with the chosen format, checks only, no AI by default", () => {
    const onImport = vi.fn();
    render(<ImportDraft canImport onImport={onImport} />);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# Title\n\nBody" } });
    fireEvent.change(screen.getByLabelText("Format"), { target: { value: "blog-short" } });
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(onImport).toHaveBeenCalledWith({
      body_md: "# Title\n\nBody",
      format: "blog-short",
      adapt: false,
      deterministic_only: true,
    });
  });

  it("warns that adapting uses the AI and its spend", () => {
    const onImport = vi.fn();
    render(<ImportDraft canImport onImport={onImport} />);
    open();
    fireEvent.change(screen.getByLabelText("Draft in Markdown"), { target: { value: "# T" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Adapt to this workspace's brand" }));
    expect(screen.getByText(/uses your AI app and counts toward the monthly limit/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Import" }));
    expect(onImport).toHaveBeenCalledWith(expect.objectContaining({ adapt: true }));
  });

  it("is disabled with a reason for viewers", () => {
    render(<ImportDraft canImport={false} onImport={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Import draft" })).toBeDisabled();
    expect(screen.getByText("Viewers cannot import drafts.")).toBeInTheDocument();
  });
});
