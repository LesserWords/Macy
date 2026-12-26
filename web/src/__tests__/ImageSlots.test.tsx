import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import "../i18n";
import type { ImageSlot } from "../components/ImageSlots";
import { DraftStudio, type StudioDraft } from "../pages/DraftStudio";

const URL_OK = "https://cdn.example.com/h.webp";
const SLOTS: ImageSlot[] = [
  { id: "hero", purpose: "hero", prompt: "Storefront at dawn", alt_text: "A shop front", aspect_ratio: "16:9" },
  { id: "chart", purpose: "inline", prompt: "Sales chart", alt_text: "Bars rise", aspect_ratio: "4:3" },
  { id: "share", purpose: "social", prompt: "Square card", alt_text: "Share card", aspect_ratio: "1:1" },
];
const BODY = "# Guide\n\nIntro line.\n\n<!-- macy:image chart -->\n\nAfter line.";

function draft(status = "pass", slots: ImageSlot[] = SLOTS): StudioDraft {
  return {
    draft: {
      id: "d-1",
      revision: 0,
      status,
      title: "Guide",
      meta_description: "",
      slug: "guide",
      body_md: BODY,
      image_slots: slots,
    },
    claims: [],
    checklist: { verdict: "pass", score: 90, checks: {}, findings: [] },
    publication: null,
    has_publisher: true,
  };
}

function renderStudio(data: StudioDraft, readOnlyReason?: string) {
  const onSlotSave = vi.fn().mockResolvedValue(true);
  render(
    <DraftStudio
      data={data}
      error={null}
      onSave={vi.fn()}
      onCheck={vi.fn()}
      onApprove={vi.fn()}
      onPublish={vi.fn()}
      onSlotSave={onSlotSave}
      readOnlyReason={readOnlyReason}
    />,
  );
  return onSlotSave;
}

const PREVIEW = {
  prompt_text: "Write one image prompt.",
  base_body_sha256: "",
  estimate: { status: "estimated", cost_usd: "0.001000", calls: 1 },
  budget: { monthly_cap_usd: "20.00", monthly_spend_usd: "0.00", monthly_remaining_usd: "20.00" },
};

async function sha(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

function renderAi(data: StudioDraft, extra: Partial<Parameters<typeof DraftStudio>[0]> = {}, readOnlyReason?: string) {
  const onAiSlotAccept = vi.fn().mockResolvedValue(true);
  render(
    <DraftStudio
      data={data}
      error={null}
      onSave={vi.fn()}
      onCheck={vi.fn()}
      onApprove={vi.fn()}
      onPublish={vi.fn()}
      onSlotSave={vi.fn()}
      onAiPreview={vi.fn().mockResolvedValue(PREVIEW)}
      onAiAccept={vi.fn()}
      onAiSlotAccept={onAiSlotAccept}
      readOnlyReason={readOnlyReason}
      {...extra}
    />,
  );
  return onAiSlotAccept;
}

const slot = (id: string) => screen.getByRole("region", { name: `Image slot: ${id}` });

function slotAiButton(id: string): HTMLElement {
  const button = within(slot(id)).queryByRole("button", { name: "Send to AI" });
  expect(button).not.toBeNull();
  return button as HTMLElement;
}

afterEach(() => vi.unstubAllGlobals());

describe("image slots in Draft Studio", () => {
  it("draws the hero at the top and an inline slot at its marker", () => {
    renderStudio(draft());
    const heading = screen.getByRole("heading", { level: 1, name: "Guide" });
    const intro = screen.getByText("Intro line.");
    const after = screen.getByText("After line.");
    expect(heading.compareDocumentPosition(slot("hero")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(slot("hero").compareDocumentPosition(intro) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(intro.compareDocumentPosition(slot("chart")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(slot("chart").compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(slot("chart")).getByText("Aspect ratio 4:3")).toBeInTheDocument();
    expect(within(slot("chart")).getByText("Sales chart")).toBeInTheDocument();
    expect(within(slot("chart")).getByText("Bars rise")).toBeInTheDocument();
  });

  it("lists social slots, and counts every slot, in the Images tab", () => {
    renderStudio(draft());
    expect(screen.queryByRole("region", { name: "Image slot: share" })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getByText("3 image slots")).toBeInTheDocument();
    expect(slot("share")).toBeInTheDocument();
  });

  it("uses the singular for one slot", () => {
    renderStudio(draft("pass", [SLOTS[2]]));
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getByText("1 image slot")).toBeInTheDocument();
  });

  it("has no Images tab when the draft has no slots", () => {
    renderStudio(draft("pass", []));
    expect(screen.queryByRole("tab", { name: "Images" })).toBeNull();
  });

  it("copies the prompt", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    renderStudio(draft());
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Copy prompt" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Storefront at dawn"));
    expect(await within(slot("hero")).findByText("Prompt copied")).toBeInTheDocument();
  });

  it("saves an https asset URL and refuses other addresses", async () => {
    const onSlotSave = renderStudio(draft());
    const hero = slot("hero");
    expect(within(hero).getByText("Asset pending")).toBeInTheDocument();
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    fireEvent.change(input, { target: { value: "http://cdn.example.com/h.webp" } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save asset" }));
    expect(within(hero).getByRole("alert")).toHaveTextContent("Use an https address.");
    expect(onSlotSave).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: URL_OK } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save asset" }));
    expect(onSlotSave).toHaveBeenCalledWith("hero", { asset_url: URL_OK });
  });

  it("shows a delivered asset", () => {
    renderStudio(draft("pass", [{ ...SLOTS[0], asset_url: URL_OK }]));
    const hero = slot("hero");
    expect(within(hero).getByText("Asset delivered")).toBeInTheDocument();
    expect(within(hero).getByRole("link", { name: URL_OK })).toHaveAttribute("href", URL_OK);
  });

  it("saves only the changed alt text or prompt", () => {
    const onSlotSave = renderStudio(draft());
    const hero = slot("hero");
    fireEvent.click(within(hero).getByRole("button", { name: "Edit alt text and prompt" }));
    fireEvent.change(within(hero).getByRole("textbox", { name: "Alt text" }), { target: { value: "New alt" } });
    fireEvent.click(within(hero).getByRole("button", { name: "Save text" }));
    expect(onSlotSave).toHaveBeenCalledWith("hero", { alt_text: "New alt" });
  });

  it("keeps Copy prompt for a viewer and says why the rest is off", () => {
    const onSlotSave = renderStudio(draft(), "Your role can read, not change.");
    const hero = slot("hero");
    expect(within(hero).getByRole("button", { name: "Copy prompt" })).toBeEnabled();
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    expect(input).toBeDisabled();
    const reason = within(hero).getByText("Your role can read, not change.");
    expect(input.getAttribute("aria-describedby")).toContain(reason.id);
    expect(within(hero).getByRole("button", { name: "Save asset" })).toBeDisabled();
    expect(within(hero).getByRole("button", { name: "Edit alt text and prompt" })).toBeDisabled();
    expect(onSlotSave).not.toHaveBeenCalled();
  });

  it("allows an asset but not a text edit on an approved draft", () => {
    renderStudio(draft("approved"));
    const hero = slot("hero");
    expect(within(hero).getByLabelText("Asset delivered (https address)")).toBeEnabled();
    const edit = within(hero).getByRole("button", { name: "Edit alt text and prompt" });
    expect(edit).toBeDisabled();
    const reason = within(hero).getByText("Alt text and prompt cannot be changed after approval.");
    expect(edit.getAttribute("aria-describedby")).toContain(reason.id);
  });

  it("locks everything once published", () => {
    renderStudio(draft("published"));
    const hero = slot("hero");
    const input = within(hero).getByLabelText("Asset delivered (https address)");
    expect(input).toBeDisabled();
    const reason = within(hero).getByText("Images cannot be changed in this status.");
    expect(input.getAttribute("aria-describedby")).toContain(reason.id);
  });

  it("draws a marker with extra spaces once, in place", () => {
    const data = draft();
    data.draft.body_md = "# Guide\n\nIntro line.\n\n<!--   macy:image   chart  -->\n\nAfter line.";
    renderStudio(data);
    expect(screen.getAllByRole("region", { name: "Image slot: chart" })).toHaveLength(1);
    fireEvent.click(screen.getByRole("tab", { name: "Images" }));
    expect(screen.getAllByRole("region", { name: "Image slot: chart" })).toHaveLength(1);
  });

  it("lists an inline slot without a marker in the Images tab as not found in the text", () => {
    for (const body of ["# Guide\n\nIntro line.", "# Guide\n\n```\n<!-- macy:image chart -->\n```\n\nAfter."]) {
      const data = draft("pass", [SLOTS[1]]);
      data.draft.body_md = body;
      const { unmount } = render(
        <DraftStudio data={data} error={null} onSave={vi.fn()} onCheck={vi.fn()} onApprove={vi.fn()} onPublish={vi.fn()} onSlotSave={vi.fn()} />,
      );
      fireEvent.click(screen.getByRole("tab", { name: "Images" }));
      expect(slot("chart")).toBeInTheDocument();
      expect(screen.getByText("Not found in the text")).toBeInTheDocument();
      unmount();
    }
  });

  it("does not let a slot with an unsafe id reach the route", () => {
    const onSlotSave = renderStudio(draft("pass", [{ ...SLOTS[0], id: "../x" }]));
    const hero = screen.getByRole("region", { name: "Image slot: ../x" });
    expect(within(hero).getByLabelText("Asset delivered (https address)")).toBeDisabled();
    expect(within(hero).getByText("This slot has an invalid ID, so it cannot be changed here.")).toBeInTheDocument();
    expect(onSlotSave).not.toHaveBeenCalled();
  });

  it("sends a slot to AI and accepts the pasted prompt through the slot route", async () => {
    const base = await sha("Sales chart");
    const onAiPreview = vi.fn().mockResolvedValue({ ...PREVIEW, base_body_sha256: base });
    const onAiSlotAccept = renderAi(draft(), { onAiPreview });
    fireEvent.click(slotAiButton("chart"));
    const dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    expect(within(dialog).queryByText("For image slot: chart")).not.toBeNull();
    expect(within(dialog).queryByText("Write the image prompt")).not.toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await waitFor(() => expect(onAiPreview).toHaveBeenCalled());
    expect(onAiPreview.mock.calls[0][0]).toMatchObject({ kind: "image_prompt", slot_id: "chart", findings: [] });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), {
      target: { value: '```json\n{"prompt": "Line chart of sales"}\n```' },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).queryByText("Line chart of sales")?.closest("ins")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    await waitFor(() =>
      expect(onAiSlotAccept).toHaveBeenCalledWith("chart", "Line chart of sales", {
        base_prompt_sha256: base,
        ai_action: { kind: "image_prompt", target: "chat" },
      }),
    );
  });

  it("accepts an integrated image_prompt run", async () => {
    const base = await sha("Sales chart");
    const onAiRun = vi.fn().mockResolvedValue({ proposal: { prompt: "Flat bar chart" }, base_body_sha256: base, slot_id: "chart" });
    const onAiSlotAccept = renderAi(draft(), { onAiRun });
    fireEvent.click(slotAiButton("chart"));
    const dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    fireEvent.click(within(dialog).getByRole("radio", { name: "Integrated AI app: runs inside Macy" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    fireEvent.click(await within(dialog).findByRole("button", { name: "Run now" }));
    await waitFor(() => expect(onAiRun).toHaveBeenCalled());
    expect(onAiRun.mock.calls[0][0]).toMatchObject({ kind: "image_prompt", slot_id: "chart", target: "integrated" });
    fireEvent.click(await within(dialog).findByRole("button", { name: "Accept changes" }));
    await waitFor(() =>
      expect(onAiSlotAccept).toHaveBeenCalledWith("chart", "Flat bar chart", {
        base_prompt_sha256: base,
        ai_action: { kind: "image_prompt", target: "integrated" },
      }),
    );
  });

  it("refuses a slot answer when the saved prompt changed since the preview", async () => {
    const onAiPreview = vi.fn().mockResolvedValue({ ...PREVIEW, base_body_sha256: await sha("Older chart") });
    const onAiSlotAccept = renderAi(draft(), { onAiPreview });
    fireEvent.click(slotAiButton("chart"));
    const dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await waitFor(() => expect(onAiPreview).toHaveBeenCalled());
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "Line chart of sales" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Accept changes" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("The draft changed after the preview.");
    expect(onAiSlotAccept).not.toHaveBeenCalled();
  });

  it("says when the pasted prompt is the saved one", async () => {
    renderAi(draft());
    fireEvent.click(slotAiButton("chart"));
    const dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    fireEvent.change(within(dialog).getByLabelText("Paste the AI's answer"), { target: { value: "Sales chart" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Show changes" }));
    expect(within(dialog).getByText("The answer matches the saved draft.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Accept changes" })).toBeNull();
  });

  it("leaves slot mode on close: the toolbar dialog works on the draft again", async () => {
    const onAiPreview = vi.fn().mockResolvedValue(PREVIEW);
    renderAi(draft(), { onAiPreview });
    fireEvent.click(slotAiButton("chart"));
    let dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    fireEvent.change(within(dialog).getByLabelText("Your instructions (optional)"), { target: { value: "Teal bars" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Discard" }));
    const toolbar = screen.getAllByRole("button", { name: "Send to AI" }).find((b) => !b.closest("section[id^='slot-']"));
    fireEvent.click(toolbar as HTMLElement);
    dialog = await screen.findByRole("dialog", { name: "Send to AI" });
    expect(within(dialog).queryByText("For image slot: chart")).toBeNull();
    expect(within(dialog).getByRole("combobox", { name: "What should the AI do?" })).toHaveValue("improve");
    expect(within(dialog).getByLabelText("Your instructions (optional)")).toHaveValue("");
    fireEvent.click(within(dialog).getByRole("button", { name: "Preview prompt" }));
    await waitFor(() => expect(onAiPreview).toHaveBeenCalled());
    expect(onAiPreview.mock.calls[0][0]).not.toHaveProperty("slot_id");
  });

  it("disables Send to AI on a slot with the reason for a viewer and after approval", () => {
    renderAi(draft(), {}, "Your role can read, not change.");
    let button = within(slot("hero")).queryByRole("button", { name: "Send to AI" });
    expect(button).not.toBeNull();
    expect(button).toBeDisabled();
    expect(button?.getAttribute("aria-describedby")).toBe(within(slot("hero")).getByText("Your role can read, not change.").id);
    cleanup();
    renderAi(draft("approved"));
    button = within(slot("hero")).queryByRole("button", { name: "Send to AI" });
    expect(button).toBeDisabled();
    const reason = within(slot("hero")).getByText("Alt text and prompt cannot be changed after approval.");
    expect(button?.getAttribute("aria-describedby")).toBe(reason.id);
  });

  it("says so when the prompt cannot be copied", async () => {
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    renderStudio(draft());
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Copy prompt" }));
    expect(await within(slot("hero")).findByText(/Could not copy/)).toBeInTheDocument();
  });
});

describe("unsaved image slot text counts as unsaved changes (#325)", () => {
  const UNSAVED = "Save or discard your changes first.";
  const full = () => screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement;

  it.each([
    ["alt text", () => fireEvent.change(within(slot("hero")).getByLabelText("Alt text"), { target: { value: "New" } })],
    [
      "asset address",
      () => fireEvent.change(within(slot("hero")).getByLabelText("Asset delivered (https address)"), { target: { value: URL_OK } }),
    ],
  ])("blocks the status actions with the reason and asks before leaving: %s", (_name, type) => {
    const onUnsavedChange = vi.fn();
    renderAi(draft(), { onUnsavedChange });
    if (_name === "alt text") fireEvent.click(within(slot("hero")).getByRole("button", { name: "Edit alt text and prompt" }));
    type();

    expect(full().disabled).toBe(true);
    expect(document.getElementById("studio-unsaved")).toHaveTextContent(UNSAVED);
    expect(full().getAttribute("aria-describedby")).toBe("studio-unsaved");
    expect(onUnsavedChange).toHaveBeenLastCalledWith(true);
  });

  it("keeps the typed text across Edit text and Back to reading", async () => {
    renderStudio(draft());
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Edit alt text and prompt" }));
    fireEvent.change(within(slot("hero")).getByLabelText("Alt text"), { target: { value: "Typed" } });
    fireEvent.click(screen.getByRole("button", { name: "Edit text" }));
    fireEvent.click(await screen.findByRole("button", { name: "Back to reading" }));

    expect(within(slot("hero")).getByLabelText("Alt text")).toHaveValue("Typed");
  });
});

describe("unsaved slot text during and after a save (#325)", () => {
  const openText = () => {
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Edit alt text and prompt" }));
    return within(slot("hero")).getByLabelText("Alt text");
  };

  it("keeps what was typed while the save ran", async () => {
    const onSlotSave = renderStudio(draft());
    let finish: (ok: boolean) => void = () => {};
    onSlotSave.mockReturnValue(new Promise<boolean>((resolve) => (finish = resolve)));
    const alt = openText();
    fireEvent.change(alt, { target: { value: "Sent" } });
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Save text" }));
    fireEvent.change(alt, { target: { value: "Typed later" } });
    finish(true);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(within(slot("hero")).getByLabelText("Alt text")).toHaveValue("Typed later");
  });

  it("follows a new prompt while its form is open and untouched", () => {
    const view = (slots: ImageSlot[]) => (
      <DraftStudio data={draft("pass", slots)} error={null} onSave={vi.fn()} onCheck={vi.fn()} onApprove={vi.fn()} onPublish={vi.fn()} onSlotSave={vi.fn()} />
    );
    const { rerender } = render(view(SLOTS));
    openText();
    const alt = within(slot("hero")).getByLabelText("Alt text");
    fireEvent.change(alt, { target: { value: "Typed" } });
    fireEvent.change(alt, { target: { value: SLOTS[0].alt_text } });
    rerender(view([{ ...SLOTS[0], alt_text: "New alt", prompt: "New prompt" }, SLOTS[1], SLOTS[2]]));
    expect(within(slot("hero")).getByLabelText("Alt text")).toHaveValue("New alt");
    expect(within(slot("hero")).getByLabelText("Prompt")).toHaveValue("New prompt");
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("offers Discard changes on the line under the bar, so slot text does not grow the bar", () => {
    renderStudio(draft());
    fireEvent.change(within(slot("hero")).getByLabelText("Asset delivered (https address)"), { target: { value: "x" } });
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
    const line = screen.getByText("Save or discard your changes first.").closest("div") as HTMLElement;
    expect(within(line).getByRole("button", { name: "Discard changes" })).toBeInTheDocument();
  });

  it("is dropped by Discard changes, also for an address that cannot be saved", () => {
    renderStudio(draft());
    const asset = () => within(slot("hero")).getByLabelText("Asset delivered (https address)");
    fireEvent.change(asset(), { target: { value: "http://not-https" } });
    fireEvent.click(within(slot("hero")).getByRole("button", { name: "Save asset" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(asset()).toHaveValue("");
    expect(within(slot("hero")).queryByRole("alert")).toBeNull();
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it.each([
    ["pass", "Edit text"],
    ["approved", "Approved"],
  ])("keeps keyboard focus in the decision bar after Discard changes on a %s draft (#353)", (status, focused) => {
    renderStudio(draft(status));
    fireEvent.change(within(slot("hero")).getByLabelText("Asset delivered (https address)"), { target: { value: "x" } });
    const discard = screen.getByRole("button", { name: "Discard changes" });
    discard.focus();
    fireEvent.click(discard);
    expect(document.activeElement?.textContent).toBe(focused);
  });
});
