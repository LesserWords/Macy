import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import "../i18n";
import { ApiError } from "../lib/api";
import { SendToAI, type AiPreview, type AiRunResult, type SendToAIProps } from "../components/SendToAI";
import { lineDiff } from "../lib/diff";

const PREVIEW: AiPreview = {
  prompt_text: "Rewrite the draft.\n\nInput:\n{}",
  base_body_sha256: "",
  estimate: { status: "estimated", cost_usd: "0.040000", calls: 14 },
  budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "8.00", monthly_remaining_usd: "12.00" },
};
const DRAFT = { title: "Guide", meta_description: "Short.", body_md: "# Guide\n\nOld line.\n\nKept line." };
async function sha(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}
beforeAll(async () => {
  PREVIEW.base_body_sha256 = await sha(DRAFT.body_md);
});

function renderDialog(extra: Partial<SendToAIProps> = {}, preview: AiPreview = PREVIEW) {
  const props = {
    draft: DRAFT,
    findings: [{ source: "quality" as const, index: 0 }],
    claims: [] as string[],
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
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter intro" } });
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
    for (const [status, text] of [
      ["unknown", /no earlier calls/i],
      ["not_tracked", /not tracked/i],
    ] as const) {
      const { dialog } = renderDialog({}, { ...PREVIEW, estimate: { status, cost_usd: null, calls: 0 } });
      await openPreview(dialog);
      expect(within(dialog).getByText(text)).toBeInTheDocument();
      cleanup();
    }
  });

  it("uses singular and plural words for the finding and call counts", async () => {
    const { dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "apply_findings" } });
    expect(within(dialog).getByText("1 finding goes with the prompt.")).toBeInTheDocument();
    await openPreview(dialog);
    expect(within(dialog).getByText(/from 14 earlier calls/)).toBeInTheDocument();
    cleanup();
    const one = renderDialog({}, { ...PREVIEW, estimate: { ...PREVIEW.estimate, calls: 1 } });
    await openPreview(one.dialog);
    expect(within(one.dialog).getByText(/from 1 earlier call\)/)).toBeInTheDocument();
  });

  it("needs instructions for a change request and findings for Apply findings", () => {
    const { dialog } = renderDialog({ findings: [] });
    const button = within(dialog).getByRole("button", { name: "Preview prompt" });
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "change_request" } });
    expect(button).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "x" } });
    expect(button).toBeEnabled();
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "apply_findings" } });
    expect(button).toBeDisabled();
  });

  it("sends at most 50 findings", async () => {
    const many = Array.from({ length: 60 }, (_, index) => ({ source: "quality" as const, index }));
    const { props, dialog } = renderDialog({ findings: many });
    fireEvent.change(within(dialog).getByLabelText("What should the AI do?"), { target: { value: "apply_findings" } });
    await openPreview(dialog);
    expect(vi.mocked(props.onPreview).mock.calls[0][0].findings).toHaveLength(50);
  });

  it("forgets the preview when the action or instructions change", async () => {
    const { dialog } = renderDialog();
    await openPreview(dialog);
    fireEvent.change(within(dialog).getByLabelText("Your instructions (optional)"), { target: { value: "more" } });
    expect(within(dialog).queryByLabelText("Prompt")).toBeNull();
  });

  it("copies the prompt", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    const { dialog } = renderDialog();
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy prompt" }));
    expect(writeText).toHaveBeenCalledWith(PREVIEW.prompt_text);
    expect(await within(dialog).findByRole("status")).toHaveTextContent("Copied");
  });

  it("selects the prompt for a manual copy when the clipboard is missing", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
    const { dialog } = renderDialog();
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Copy prompt" }));
    expect(await within(dialog).findByRole("status")).toHaveTextContent(/Ctrl\+C/);
  });

  it("shows a diff of the pasted answer and accepts the changed body", async () => {
    const { props, dialog } = renderDialog();
    await openPreview(dialog);
    const answer = JSON.stringify({ ...DRAFT, body_md: "# Guide\n\nNew line.\n\nKept line." });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "```json\n" + answer + "\n```" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    // Not colour alone: a visible mark and a word for screen readers.
    expect(within(dialog).getByText("Old line.").closest("del")).toHaveTextContent("− Removed: Old line.");
    expect(within(dialog).getByText("New line.").closest("ins")).toHaveTextContent("+ Added: New line.");
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    await waitFor(() =>
      expect(props.onAccept).toHaveBeenCalledWith(
        { body_md: "# Guide\n\nNew line.\n\nKept line." },
        { base_body_sha256: PREVIEW.base_body_sha256, ai_action: { kind: "improve", target: "chat" } },
      ),
    );
  });

  it("lists the sourced claims the answer removes", () => {
    const { dialog } = renderDialog({ claims: ["Old line.", "Kept line."] });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Guide\n\nKept line." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    const removed = within(dialog).getByRole("list", { name: "Sourced claims the answer removes" });
    expect(within(removed).getByText("Old line.")).toBeInTheDocument();
    expect(within(removed).queryByText("Kept line.")).toBeNull();
  });

  it("drops a blank title or description from the answer", () => {
    const { props, dialog } = renderDialog();
    const answer = JSON.stringify({ title: "", meta_description: " ", body_md: "# Guide\n\nNew." });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: answer } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(props.onAccept).toHaveBeenCalledWith({ body_md: "# Guide\n\nNew." }, { ai_action: { kind: "improve", target: "chat" } });
  });

  it("blocks Accept when the saved body changed since the preview", async () => {
    const { props, dialog } = renderDialog({}, { ...PREVIEW, base_body_sha256: "0".repeat(64) });
    await openPreview(dialog);
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("The draft changed after the preview");
    expect(props.onAccept).not.toHaveBeenCalled();
  });

  it("closes only after the save worked", async () => {
    const onAccept = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    const { dialog } = renderDialog({ onAccept });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    await waitFor(() => expect(onAccept).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("dialog", { name: "Send to AI" })).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Send to AI" })).toBeNull());
  });

  it("takes a plain Markdown answer as the new body", () => {
    const { props, dialog } = renderDialog();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# Guide\n\nOnly line." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(props.onAccept).toHaveBeenCalledWith({ body_md: "# Guide\n\nOnly line." }, { ai_action: { kind: "improve", target: "chat" } });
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
    expect(within(dialog).getByText("Viewers can read drafts but not change them.")).toBeVisible();
  });

  it("asks to save unsaved edits before previewing", () => {
    const { props, dialog } = renderDialog({ dirty: true });
    expect(within(dialog).getByText(/unsaved edits/i)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Preview prompt" })).toBeDisabled();
    expect(props.onPreview).not.toHaveBeenCalled();
  });

  it("shows why a save failed inside the dialog and keeps it open", async () => {
    const onAccept = vi.fn().mockRejectedValue(new ApiError(409, "CONFLICT", "Someone else edited this draft", ""));
    const { dialog } = renderDialog({ onAccept });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone else edited this draft");
  });

  it("uses the plain-language text for known error codes", async () => {
    const { dialog } = renderDialog({ onPreview: vi.fn().mockRejectedValue(new ApiError(403, "PERMISSION_DENIED", "raw", "")) });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Your role cannot do this.");
  });

  it("keeps the body check after the preview is cleared, and sends one save per click", async () => {
    let finish: (ok: boolean) => void = () => undefined;
    const onAccept = vi.fn().mockReturnValue(new Promise<boolean>((resolve) => (finish = resolve)));
    const { dialog } = renderDialog({ onAccept }, { ...PREVIEW, base_body_sha256: "0".repeat(64) });
    await openPreview(dialog);
    fireEvent.change(within(dialog).getByLabelText("Your instructions (optional)"), { target: { value: "more" } });
    expect(within(dialog).queryByLabelText("Prompt")).toBeNull();
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("The draft changed after the preview");
    expect(onAccept).not.toHaveBeenCalled();
    cleanup();
    const ok = renderDialog({ onAccept });
    fireEvent.change(within(ok.dialog).getByLabelText("Paste the AI's answer"), { target: { value: "# New" } });
    fireEvent.click(within(ok.dialog).getByRole("button", { name: "Show changes" }));
    const accept = within(ok.dialog).getByRole("button", { name: "Accept changes" });
    fireEvent.click(accept);
    expect(accept).toBeDisabled();
    fireEvent.click(accept);
    finish(true);
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Send to AI" })).toBeNull());
    expect(onAccept).toHaveBeenCalledTimes(1);
  });

  it("discards the dialog with a Discard button", () => {
    renderDialog();
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(screen.queryByRole("dialog", { name: "Send to AI" })).toBeNull();
  });

  it("shows a failed preview inside the dialog and stays open", async () => {
    const { dialog } = renderDialog({ onPreview: vi.fn().mockRejectedValue(new Error("Monthly limit reached")) });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Monthly limit reached");
    expect(within(dialog).getByRole("button", { name: "Preview prompt" })).toBeEnabled();
  });
});

const RUN: AiRunResult = {
  proposal: { ...DRAFT, body_md: "# Guide\n\nRun line.\n\nKept line." },
  base_body_sha256: "",
};

describe("Send to AI, integrated target (M18-06 S4)", () => {
  beforeAll(() => {
    RUN.base_body_sha256 = PREVIEW.base_body_sha256;
  });

  it("runs the integrated AI and accepts the proposal with the body hash it read", async () => {
    const onRun = vi.fn().mockResolvedValue(RUN);
    const { props, dialog } = renderDialog({ onRun });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    expect(within(dialog).queryByLabelText("Paste the AI's answer")).toBeNull();
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    await waitFor(() =>
      expect(onRun).toHaveBeenCalledWith({
        kind: "improve",
        instructions: undefined,
        findings: [],
        target: "integrated",
        confirm_unknown_cost: false,
      }),
    );
    expect((await within(dialog).findByText("Run line.")).closest("ins")).not.toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    await waitFor(() =>
      expect(props.onAccept).toHaveBeenCalledWith(
        { body_md: RUN.proposal.body_md },
        { base_body_sha256: RUN.base_body_sha256, ai_action: { kind: "improve", target: "integrated" } },
      ),
    );
  });

  it("needs Send without an estimate when the cost is unknown or not tracked", async () => {
    const onRun = vi.fn().mockResolvedValue(RUN);
    const { dialog } = renderDialog({ onRun }, { ...PREVIEW, estimate: { status: "not_tracked", cost_usd: null, calls: 0 } });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    await openPreview(dialog);
    const run = within(dialog).getByRole("button", { name: "Run now" });
    expect(run).toBeDisabled();
    fireEvent.click(within(dialog).getByRole("checkbox", { name: "Send without an estimate" }));
    fireEvent.click(run);
    await waitFor(() => expect(onRun).toHaveBeenCalledWith(expect.objectContaining({ confirm_unknown_cost: true })));
  });

  it("keeps the integrated target off for a viewer, with the reason", () => {
    const reason = "Viewers can read drafts but not change them.";
    const { dialog } = renderDialog({ onRun: vi.fn(), readOnlyReason: reason });
    const radio = within(dialog).getByRole("radio", { name: /Integrated/ });
    expect(radio).toBeDisabled();
    expect(radio.closest("label")).toHaveAttribute("title", reason);
  });

  it("says plainly when another editor saved after the run, and allows another run", async () => {
    const onRun = vi.fn().mockResolvedValue(RUN);
    const onAccept = vi.fn().mockRejectedValue(new ApiError(409, "DRAFT_CHANGED", "raw", ""));
    const { dialog } = renderDialog({ onRun, onAccept });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    fireEvent.click(await within(dialog).findByRole("button", { name: "Accept changes" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Someone saved this draft after the AI read it");
    expect(within(dialog).getByRole("button", { name: "Run now" })).toBeEnabled();
  });

  it("shows a refused run inside the dialog", async () => {
    const onRun = vi.fn().mockRejectedValue(new ApiError(402, "BUDGET_CAP_EXCEEDED", "raw", ""));
    const { dialog } = renderDialog({ onRun });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("You reached your spending limit.");
  });

  it("opens on Apply findings with the findings Ask AI to Fix chose", async () => {
    const onPreview = vi.fn().mockResolvedValue(PREVIEW);
    render(
      <SendToAI
        draft={DRAFT}
        findings={[
          { source: "quality", index: 0 },
          { source: "review", index: 1 },
        ]}
        claims={[]}
        dirty={false}
        onPreview={onPreview}
        onAccept={vi.fn()}
        request={{ findings: [{ source: "review", index: 1 }], seq: 1 }}
      />,
    );
    const dialog = screen.getByRole("dialog", { name: "Send to AI" });
    expect(within(dialog).getByLabelText("What should the AI do?")).toHaveValue("apply_findings");
    expect(within(dialog).getByText("1 finding goes with the prompt.")).toBeInTheDocument();
    await openPreview(dialog);
    expect(onPreview).toHaveBeenCalledWith({ kind: "apply_findings", instructions: undefined, findings: [{ source: "review", index: 1 }] });
  });
});

describe("Send to AI, local target (M18-06 S5)", () => {
  beforeAll(() => {
    RUN.base_body_sha256 = PREVIEW.base_body_sha256;
  });

  it("disables Local AI with a visible reason when it is not set up", () => {
    const { dialog } = renderDialog({ onRun: vi.fn() });
    const radio = within(dialog).getByRole("radio", { name: /Local/ });
    expect(radio).toBeDisabled();
    const note = within(dialog).getByText("Not set up", { selector: "[id]" });
    expect(radio).toHaveAccessibleDescription("Not set up");
    expect(note).toBeVisible();
  });

  it("gives a viewer the read-only reason as visible text on Local AI", () => {
    const reason = "Viewers can read drafts but not change them.";
    const { dialog } = renderDialog({ onRun: vi.fn(), localAvailable: true, readOnlyReason: reason });
    expect(within(dialog).getByRole("radio", { name: /Local/ })).toBeDisabled();
    expect(within(dialog).getByRole("radio", { name: /Local/ })).toHaveAccessibleDescription(reason);
  });

  it("runs the local AI for free and accepts with target local", async () => {
    const onRun = vi.fn().mockResolvedValue(RUN);
    const { props, dialog } = renderDialog({ onRun, localAvailable: true }, { ...PREVIEW, estimate: { status: "not_tracked", cost_usd: null, calls: 0 } });
    const radio = within(dialog).getByRole("radio", { name: /Local/ });
    expect(radio).toBeEnabled();
    fireEvent.click(radio);
    await openPreview(dialog);
    expect(within(dialog).getByText(/US\$ 0|\$0\.00/)).toBeInTheDocument();
    expect(within(dialog).queryByRole("checkbox", { name: "Send without an estimate" })).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    await waitFor(() =>
      expect(onRun).toHaveBeenCalledWith({ kind: "improve", instructions: undefined, findings: [], target: "local", confirm_unknown_cost: false }),
    );
    fireEvent.click(await within(dialog).findByRole("button", { name: "Accept changes" }));
    await waitFor(() =>
      expect(props.onAccept).toHaveBeenCalledWith(
        { body_md: RUN.proposal.body_md },
        { base_body_sha256: RUN.base_body_sha256, ai_action: { kind: "improve", target: "local" } },
      ),
    );
  });
});

describe("Send to AI, broken pasted answer (#310)", () => {
  const BROKEN = "This answer is not valid JSON with body_md. Paste the whole answer again, or only the Markdown text.";
  const BROKEN_SLOT = "This answer is not valid JSON with prompt. Paste it again, or only the new prompt.";
  const paste = (dialog: HTMLElement, value: string) => {
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
  };

  it.each([
    ["bare broken JSON", "{bad json"],
    ["a fenced broken JSON block", "```json\n{bad json\n```"],
    ["chatty text naming body_md", 'Sure! Here it is: {"title": "x", "body_md": "# New"} Hope this helps.'],
    ["a bare fence around broken JSON", "```\n{bad json\n```"],
    ["a bare fence with curly quotes", "```\n{“body_md”: “x”}\n```"],
    ["prose followed by curly-quote JSON", "Here is the new text: {“body_md”: “x”}"],
    ["a JSON array", '[{"title":"x","content":"y"}]'],
    ["a bare JSON string", '"just a string"'],
    ["prose followed by an object without body_md", 'Here it is:\n{"title":"x","content":"y"}'],
    ["prose followed by a fenced JSON block", 'Here it is:\n```json\n{"title":"x"}\n```'],
    ["prose followed by a pretty-printed object", 'Here it is:\n{\n  "title": "x"\n}'],
  ])("shows an error and no changes for %s", (_name, value) => {
    const { dialog } = renderDialog();
    paste(dialog, value);
    expect(within(dialog).getByRole("alert")).toHaveTextContent(BROKEN);
    expect(within(dialog).queryByRole("region", { name: "Changes" })).toBeNull();
    expect(within(dialog).queryByRole("button", { name: "Accept changes" })).toBeNull();
  });

  it("marks the broken field with aria-invalid", () => {
    const { dialog } = renderDialog();
    const field = within(dialog).getByLabelText("Paste the AI's answer");
    expect(field).not.toHaveAttribute("aria-invalid", "true");
    paste(dialog, "{bad json");
    expect(field).toHaveAttribute("aria-invalid", "true");
  });

  it("puts the error below the field and links it with aria-describedby", () => {
    const { dialog } = renderDialog();
    paste(dialog, "{bad json");
    const field = within(dialog).getByLabelText("Paste the AI's answer");
    const alert = within(dialog).getByRole("alert");
    expect(field.compareDocumentPosition(alert) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(alert.id).toBeTruthy();
    expect((field.getAttribute("aria-describedby") ?? "").split(/\s+/)).toContain(alert.id);
    expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "Show changes" }));
  });

  it.each([
    ["plain Markdown", "# Guide\n\nOnly line."],
    ["Markdown with an object inside a code fence", '# Guide\n\n```\n{"a": 1}\n```'],
    ["Markdown that starts with a link", "[the report](https://example.test/r) says more.\n\nSecond line."],
    ["valid JSON", JSON.stringify({ ...DRAFT, body_md: "# Guide\n\nNew line.\n\nKept line." })],
  ])("still previews %s", (_name, value) => {
    const { dialog } = renderDialog();
    paste(dialog, value);
    expect(within(dialog).queryByRole("alert")).toBeNull();
    expect(within(dialog).getByRole("region", { name: "Changes" })).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Accept changes" })).toBeInTheDocument();
  });

  describe("on an image prompt", () => {
    function renderSlot() {
      render(
        <SendToAI
          draft={DRAFT}
          findings={[]}
          claims={[]}
          dirty={false}
          onPreview={vi.fn().mockResolvedValue(PREVIEW)}
          onAccept={vi.fn()}
          onSlotAccept={vi.fn()}
          slots={[{ id: "hero", prompt: "Old prompt." }]}
          request={{ findings: [], seq: 1, slotId: "hero" }}
        />,
      );
      return screen.getByRole("dialog", { name: "Send to AI" });
    }

    it("shows the prompt error and no changes for broken JSON", () => {
      const dialog = renderSlot();
      paste(dialog, "{bad json");
      expect(within(dialog).getByRole("alert")).toHaveTextContent(BROKEN_SLOT);
      expect(within(dialog).queryByRole("region", { name: "Changes" })).toBeNull();
    });

    it.each([
      ["JSON with a prompt", '{"prompt": "New prompt."}'],
      ["a plain prompt", "New prompt."],
    ])("still previews %s", (_name, value) => {
      const dialog = renderSlot();
      paste(dialog, value);
      expect(within(dialog).queryByRole("alert")).toBeNull();
      expect(within(dialog).getByRole("region", { name: "Changes" })).toBeInTheDocument();
    });
  });
});

describe("Send to AI, passage (#200)", () => {
  const passage = { text: "Old line.", occurrence: 0 };
  const ask = (extra: Partial<SendToAIProps> = {}, p = passage) =>
    renderDialogClosed({ request: { findings: [], seq: 1, passage: p }, ...extra });

  function renderDialogClosed(extra: Partial<SendToAIProps>) {
    const props = {
      draft: DRAFT,
      findings: [{ source: "quality" as const, index: 0 }],
      claims: [] as string[],
      dirty: false,
      onPreview: vi.fn().mockResolvedValue(PREVIEW),
      onAccept: vi.fn(),
      ...extra,
    };
    render(<SendToAI {...props} />);
    return { props, dialog: screen.getByRole("dialog", { name: "Send to AI" }) };
  }

  it("opens on Change request with the passage and sends it", async () => {
    const { props, dialog } = ask();
    expect(within(dialog).getByLabelText("What should the AI do?")).toHaveValue("change_request");
    expect(within(dialog).getByRole("region", { name: "Passage" })).toHaveTextContent("Old line.");
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter" } });
    await openPreview(dialog);
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "change_request", instructions: "shorter", findings: [], passage });
  });

  it("refuses a passage that is not in the text", () => {
    const { props, dialog } = ask({}, { text: "A line that is gone.", occurrence: 0 });
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter" } });
    expect(within(dialog).getByText("This passage is no longer in the text. Choose it again.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Preview prompt" })).toBeDisabled();
    expect(props.onPreview).not.toHaveBeenCalled();
  });

  it("lets a viewer preview a passage change", async () => {
    const { props, dialog } = ask({ readOnlyReason: "Viewers can read drafts but not change them." });
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter" } });
    await openPreview(dialog);
    expect(props.onPreview).toHaveBeenCalledWith(expect.objectContaining({ passage }));
  });

  it("runs the integrated target on the passage", async () => {
    const onRun = vi.fn().mockResolvedValue({ proposal: { title: "Guide", meta_description: "", body_md: "# Guide\n\nNew." }, base_body_sha256: "a" });
    const { dialog } = ask({ onRun });
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter" } });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Integrated/ }));
    await openPreview(dialog);
    fireEvent.click(within(dialog).getByRole("button", { name: "Run now" }));
    await waitFor(() => expect(onRun).toHaveBeenCalledWith(expect.objectContaining({ kind: "change_request", passage, target: "integrated" })));
  });

  it("goes back to the whole draft", async () => {
    const { props, dialog } = ask();
    fireEvent.click(within(dialog).getByRole("button", { name: "Whole draft" }));
    expect(within(dialog).queryByRole("region", { name: "Passage" })).not.toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("What should change?"), { target: { value: "shorter" } });
    await openPreview(dialog);
    expect(props.onPreview).toHaveBeenCalledWith({ kind: "change_request", instructions: "shorter", findings: [] });
  });
});
