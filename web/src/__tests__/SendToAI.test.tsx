import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import { SendToAI, type AiPreview, type SendToAIProps } from "../components/SendToAI";
import { lineDiff } from "../lib/diff";

const PREVIEW: AiPreview = {
  prompt_text: "Rewrite the draft.\n\nInput:\n{}",
  base_body_sha256: "abc",
  estimate: { status: "estimated", cost_usd: "0.040000", calls: 14 },
  budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "8.00", monthly_remaining_usd: "12.00" },
};
const DRAFT = { title: "Guide", meta_description: "Short.", body_md: "# Guide\n\nOld line.\n\nKept line." };

function renderDialog(extra: Partial<SendToAIProps> = {}, preview: AiPreview = PREVIEW) {
  const props = {
    draft: DRAFT,
    findings: [{ source: "quality" as const, index: 0 }],
    dirty: false,
    onPreview: vi.fn().mockResolvedValue(preview),
    onAccept: vi.fn(),
    ...extra,
  };
  render(<SendToAI {...props} />);
  fireEvent.click(screen.getByRole("button", { name: "Send to AI" }));
  return { props, dialog: screen.getByRole("dialog", { name: "Send to AI" }) };
}

async function openPreview(dialog: HTMLElement) {
  fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
  await within(dialog).findByLabelText("Prompt");
}

afterEach(() => vi.unstubAllGlobals());

describe("lineDiff", () => {
  it("marks removed, added and kept lines in order", () => {
    expect(lineDiff("a\nb\nc", "a\nx\nc")).toEqual([
      { op: "same", line: "a" },
      { op: "del", line: "b" },
      { op: "add", line: "x" },
      { op: "same", line: "c" },
    ]);
  });

  it("returns only kept lines for equal texts and handles empty input", () => {
    expect(lineDiff("a\nb", "a\nb").every((l) => l.op === "same")).toBe(true);
    expect(lineDiff("", "a")).toEqual([{ op: "add", line: "a" }]);
  });
});

describe("Send to AI (M18-06 S3b)", () => {
  it("offers the open chat and shows the other targets as unavailable", () => {
    const { dialog } = renderDialog();
    expect(within(dialog).getByRole("radio", { name: /Open chat/ })).toBeChecked();
    expect(within(dialog).getByRole("radio", { name: /Integrated/ })).toBeDisabled();
    expect(within(dialog).getByRole("radio", { name: /Local/ })).toBeDisabled();
  });

  it("previews the prompt for the chosen action with its cost and budget", async () => {
    const { props, dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "change_request" } });
    fireEvent.change(within(dialog).getByLabelText("Your instructions (optional)"), { target: { value: "shorter intro" } });
    await openPreview(dialog);
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "change_request", instructions: "shorter intro", findings: [] });
    expect(within(dialog).getByLabelText("Prompt")).toHaveValue(PREVIEW.prompt_text);
    expect(within(dialog).getByText(/\$0\.04.*14/)).toBeInTheDocument();
    expect(within(dialog).getByText(/\$12\.00/)).toBeInTheDocument();
  });

  it("sends the findings only for Apply findings", async () => {
    const { props, dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "apply_findings" } });
    await openPreview(dialog);
    expect(props.onPreview).toHaveBeenCalledWith({
      kind: "apply_findings",
      instructions: undefined,
      findings: [{ source: "quality", index: 0 }],
    });
  });

  it("says when the cost is unknown or not tracked", async () => {
    const unknown = renderDialog({}, { ...PREVIEW, estimate: { status: "unknown", cost_usd: null, calls: 0 } });
    await openPreview(unknown.dialog);
    expect(within(unknown.dialog).getByText(/no earlier calls/i)).toBeInTheDocument();
  });

  it("copies the prompt", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    const { dialog } = renderDialog();
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy prompt" }));
    expect(writeText).toHaveBeenCalledWith(PREVIEW.prompt_text);
    expect(await within(dialog).findByText("Copied")).toBeInTheDocument();
  });

  it("shows a diff of the pasted answer and accepts the changed body", async () => {
    const { props, dialog } = renderDialog();
    await openPreview(dialog);
    const answer = JSON.stringify({ ...DRAFT, body_md: "# Guide\n\nNew line.\n\nKept line." });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "```json\n" + answer + "\n```" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).getByText("Old line.").closest("del")).not.toBeNull();
    expect(within(dialog).getByText("New line.").closest("ins")).not.toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(props.onAccept).toHaveBeenCalledWith({ body_md: "# Guide\n\nNew line.\n\nKept line." });
  });

  it("takes a plain Markdown answer as the new body", () => {
    const { props, dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Guide\n\nOnly line." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(props.onAccept).toHaveBeenCalledWith({ body_md: "# Guide\n\nOnly line." });
  });

  it("does not offer Accept when the answer equals the saved draft", () => {
    const { dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: DRAFT.body_md } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).getByText("The answer matches the saved draft.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Accept changes" })).toBeNull();
  });

  it("lets a viewer preview and copy but not accept", async () => {
    const { dialog } = renderDialog({ readOnlyReason: "Viewers can read drafts but not change them." });
    await openPreview(dialog);
    expect(within(dialog).getByRole("button", { name: "Copy prompt" })).toBeEnabled();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).getByRole("button", { name: "Accept changes" })).toBeDisabled();
  });

  it("asks to save unsaved edits before previewing", () => {
    const { props, dialog } = renderDialog({ dirty: true });
    expect(within(dialog).getByText(/unsaved edits/i)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Preview prompt" })).toBeDisabled();
    expect(props.onPreview).not.toHaveBeenCalled();
  });

  it("keeps the dialog open when the preview fails", async () => {
    const { dialog } = renderDialog({ onPreview: vi.fn().mockRejectedValue(new Error("x")) });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await waitFor(() => expect(within(dialog).getByRole("button", { name: "Preview prompt" })).toBeEnabled());
    expect(screen.getByRole("dialog", { name: "Send to AI" })).toBeInTheDocument();
  });
});
